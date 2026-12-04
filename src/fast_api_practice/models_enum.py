from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Enum, ForeignKey, Index, func, text, String

from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

class Status(StrEnum):
    INCOMPLETE = "incomplete"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", passive_deletes=True
    )
    # Use passive_deletes=True. You have ondelete="CASCADE" on the foreign keys and cascade="all, 
    # delete-orphan" on the relationships. Adding passive_deletes=True tells SQLAlchemy to let 
    # Postgres do the deleting instead of loading every child row first:

"""
--------------------------------  relationship --------------------------------------------------------------------------

user_id: Mapped[int] = mapped_column(
    ForeignKey("users.id", ondelete="CASCADE")
)

This establishes a database-level foreign key relationship.
But it doesn't create convenient Python-level navigation between objects. 

With relationships, we can do

user = session.get(User, 1)
print(user.tasks)

task = session.get(Task, 1)
print(task.user.name)   

Without relationships, we would generally need separate queries.

- relationships make SQLAlchemy much more convenient.

One important distinction:  
- ForeignKey(..., ondelete="CASCADE") handles deletion at the database level.
- cascade="all, delete-orphan" handles deletion through SQLAlchemy's ORM.

They complement each other, but they are not interchangeable.
"""

class Task(Base):
    __tablename__ = "tasks"

    __table_args__ = (
        CheckConstraint(
            "estimated_minutes > 0", 
            name="ck_tasks_estimate_positive"
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    estimated_minutes: Mapped[int]

    # Practical choice: Python StrEnum  + VARCHAR + CHECK (easy to migrate)
    status: Mapped[Status] = mapped_column(
        Enum(
            Status,
            name="task_status",
            native_enum=False,
            create_constraint=True, 
            # default is False, so without it you get a plain VARCHAR with no CHECK. This is what your CheckConstraint
            # CheckConstraint = True was trying to ask for
            values_callable=lambda e: [m.value for m in e],
            # values_callable: by default, SQLAlchemy stores the enum member names ("INCOMPLETE"), not the 
            # values ("incomplete"). The callable makes it store "incomplete", "in_progress", "completed", 
            # matching our design and anything that reads the table directly.
        ),
        server_default=Status.INCOMPLETE.value, # pass a plain string for the server default so the DDL renders 
                                                # cleanly as DEFAULT 'incomplete'.
        default=Status.INCOMPLETE,
    )
    
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True
    )
    """
    index=True
    Imagine a user has 10000 tasks.
    This query is frequently used ->  SELECT * FROM tasks WHERE user_id = 5;

    An index on user_id can make this query considerably faster.
    Similarly, indexing task_id helps when retrieving time logs for a task.

    Why the query gets faster?

    Without an index: The database performs a Full Table Scan, reading every single row in the tasks table 
    from top to bottom to check if user_id == 5. As the table grows to hundreds of thousands of rows across 
    all users, this slows down dramatically.

    With an index (index=True): The database maintains a sorted lookup structure (typically a B-Tree) mapping 
    each user_id directly to its row locations on disk. Instead of scanning the entire table, it jumps straight 
    to user_id = 5 in logarithmic time (O(logN)).

    Unlike primary keys, foreign keys are not automatically indexed by most relational databases (such as 
    PostgreSQL and SQLite).

    • Cascading Deletes: When a user is deleted (ondelete="CASCADE"), the database must find and delete all their 
    tasks. Without an index on user_id, deleting a single user locks and scans the entire tasks table.


    The Trade-off
    • Faster Reads, Slightly Slower Writes: Every INSERT, UPDATE (on user_id), or DELETE on tasks has to update 
    both the table and the index. For a high-read query pattern like fetching a user's tasks, this tiny write 
    overhead is well worth the massive read speedup.

    The index stores all user_id values in sorted order, which groups all user_id = 5 entries right next to each 
    other inside the index, even though the actual rows in the main table remain scattered in whatever order they 
    were inserted.

    -------------   The Main Table (tasks) — Unsorted Heap -------------------------------------------

    In the actual table, rows are simply appended as users create tasks over time. Notice how user_id = 5 is 
    scattered across different disk locations (Row IDs):


    Row_Location_(Pointer)	task.id	    user_id	        title
    Row #101	            1	        2	            "Buy milk"
    Row #102	            2	        5	            "Fix login bug"
    Row #103	            3	        8	            "Call dentist"
    Row #104	            4	        5	            "Write unit tests"
    Row #105	            5	        1	            "Pay rent"
    Row #106	            6	        5	            "Deploy to staging"


    Without an index, finding user_id = 5 forces the database to read Row #101 through Row #106 one by one.

    ---------------------------- The Index (ix_tasks_user_id) - Sorted B-Tree ----------------------------

    When you set index=True, the database builds a separate, sorted lookup structure (a B-Tree). At the 
    bottom level (the Leaf Nodes), every user_id is sorted numerically and paired with a pointer back to 
    the main table:

    """
    # Index B-Tree (`ix_tasks_user_id`): sorts & groups `user_id` values
    #
    #             [ Root Node: user_id <= 4 | user_id >= 5 ]
    #                    /                          \
    #                   v                            v
    #   [ Left Leaf ]                        [ Right Leaf ]
    #   +---------+------------+             +---------+------------+
    #   | user_id | Table Ptr  |             | user_id | Table Ptr  |
    #   +---------+------------+             +---------+------------+
    #   | 1       | -> Row #105|             | 5       | -> Row #102| <--+
    #   | 2       | -> Row #101|             | 5       | -> Row #104|    | Grouped
    #   | ...     | ...        |             | 5       | -> Row #106| <--+ together!
    #   +---------+------------+             | 8       | -> Row #103|
    #                                        +---------+------------+   


    """

    How SELECT * FROM tasks WHERE user_id = 5; Executes

    1. Jump to 5 in the B-Tree: Starting at the Root Node, the database sees 5 >= 5 and immediately jumps to 
    the right leaf node (skipping millions of rows for users 1–4).
    2. Read the Grouped Pointers: Because all 5s sit right next to each other in the leaf node, it grabs 
    the pointers (Row #102, Row #104, Row #106) in one tiny sequential read and stops the moment it hits user_id = 8.
    3. Fetch the Full Rows: It uses those exact pointers to jump directly to Rows #102, #104, and #106 in the main 
    table to return the title and other columns.

    """


    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    completed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    user: Mapped["User"] = relationship(back_populates="tasks")

    time_logs: Mapped[list["TimeLog"]] = relationship(
            back_populates="task", cascade="all, delete-orphan", passive_deletes=True
    )

"""
-----------------------------    CheckConstraint ------------------------------------------------------------------

While this is valid -> StatusType = Literal["incomplete", "in_progress", "completed"]
This is perfectly valid Python typing.
However, there is one important distinction: Literal does not enforce the allowed values at the database level.

CheckConstraint(
    "status IN ('incomplete', 'in_progress', 'completed')",
    name="ck_tasks_status",
)

Why is this useful?

This:
status: Mapped[StatusType] = mapped_column(
    server_default="incomplete",
    default="incomplete"
)

- Python's type checker understands that only three values are expected.
- But SQLAlchemy and your database don't automatically enforce the Literal restriction.
- For example, this could potentially be inserted:
    task.status = "pending"

The database might accept it.
With CheckConstraint, the database rejects invalid values.


"""


class TimeLog(Base):
    __tablename__ = "time_logs"

    __table_args__ = (
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_time_logs_end_after_start",
        ),
        # At most one open session (ended_at IS NULL) per task
        Index(
            "uq_one_open_session_per_task",
            "task_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    """
    ------------------ Unique partial index ------------------------------------------------------------------------

    Index(
        "uq_one_open_session_per_task",
        "task_id",
        unique=True,
        postgresql_where=text("ended_at IS NULL"),
    )  

    This is particularly interesting.

    Your application has a time-tracking feature.

    Imagine a user starts tracking a task: 
    ID	Task ID	    Started At	    Ended At
    1	10	        10:00	        NULL
    2	10	        10:30	        NULL

    Both records represent active sessions.

    This is probably undesirable.

    The partial unique index ensures that a task can have only one active time-tracking session.

    However, notice:
    postgresql_where=text("ended_at IS NULL")
    This is PostgreSQL-specific.

    If you're using PostgreSQL, excellent.

    If you're using SQLite, this condition won't be applied as a SQLite partial index. You would need 
    to configure a SQLite-specific sqlite_where as well.
    """

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    task: Mapped["Task"] = relationship(back_populates="time_logs")

"""
Checks by pydantic validation vis-a-vis database constraints

Pydantic validation and database constraints serve complementary purposes.

However, there is an important distinction.

1. What Pydantic can handle
Suppose your request schema looks like this:

from pydantic import BaseModel, Field
from typing import Literal

StatusType = Literal["incomplete", "in_progress", "completed"]


class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    estimated_minutes: int = Field(gt=0)
    status: StatusType = "incomplete"

Now Pydantic automatically validates incoming requests.

For example:
Incoming value	                        Result
estimated_minutes: 30	                Accepted
estimated_minutes: 0	                Rejected
estimated_minutes: -10	                Rejected
status: "completed"	                    Accepted
status: "pending"	                    Rejected
Empty title	                            Rejected


So you don't need to manually write these validations in your API endpoints.

2. Then why do we need database constraints?
Consider this scenario:

You have two ways of inserting data:
1. Through your FastAPI endpoint using Pydantic.
2. Directly through SQLAlchemy, a database script, an admin tool, or another service.

The second method can bypass Pydantic completely.

For example:

task = Task(
    title="Learn FastAPI",
    estimated_minutes=-20,
    status="pending",
    user_id=1
)

session.add(task)
session.commit()

3. What should go where?

I'd divide responsibilities like this:
Validation / Rule	                            Pydantic	                    Database

Title cannot be empty	                        Yes	                            Optional
Maximum title length	                        Yes	                            Optional
Estimated minutes greater than zero	            Yes	                            Yes
Valid status values	                            Yes	                            Yes
Email format	                                Yes	                            Optional
Email uniqueness	                            Can check beforehand	        Yes
Foreign key existence	                        Can validate beforehand	        Yes
One active timer per task	                    Can check beforehand	        Yes
User authorization	                            Yes	                            Not a substitute

4. My recommendation for your project
I'd follow this architecture:

                    User Request
                    Incoming JSON
                        |
                        V
                    Pydantic
                    Input validation, types, lengths, ranges, required fields
                        |
                        V
                    FastAPI / Service Layer
                    Business logic, authorization, task state transitions
                        |
                        V
                    SQLAlchemy
                    ORM operations and database interaction
                        |
                        V
                    Database Constraints
                    Final data-integrity enforcement

The principle I would follow is:
- Pydantic: Is the incoming data acceptable?
- Service layer: Is this operation allowed?
- Database: Is this data structurally valid and consistent?


Never rely on Pydantic for uniqueness, foreign-key integrity, or concurrent operations. Two 
requests can pass the same preliminary check simultaneously. The database must enforce those rules.

"""


"""
-----------  The difference btw the ORM's object mgmt and the database's own mechanisms ------------------------

Let's understand this with your User, Task, and TimeLog models.

1. First, what does the ORM actually do?
ORM stands for Object Relational Mapper.

It lets you work with Python objects instead of writing SQL queries manually.

For example:
user = User(name="Aman", email="aman@example.com")

db.add(user)
db.commit()

Here:
- User(...) creates a Python object in memory.
- db.add(user) registers that object with SQLAlchemy's session.
- db.commit() sends the necessary SQL statements to the database and commits the transaction.

So yes, SQLAlchemy maintains objects in memory.

This is commonly called the Session and Identity Map mechanism.

However, remember that db.add() doesn't immediately insert the record into PostgreSQL. SQLAlchemy
generally sends the SQL during a flush, which normally happens automatically before a commit.

2. What is the difference between database cascade and ORM cascade?
Let's take your models.

A user has multiple tasks, and each task can have multiple time logs.

Suppose you delete User 1. You want all their tasks and all associated time logs deleted.

There are two mechanisms that can achieve this.

A. Database-level cascade
In your foreign key:
user_id: Mapped[int] = mapped_column(
    ForeignKey("users.id", ondelete="CASCADE")
)
This translates into a database-level foreign key constraint conceptually equivalent to:
DELETE FROM users WHERE id = 1;

PostgreSQL itself understands that tasks referencing User 1 must also be deleted.

It doesn't need SQLAlchemy to individually delete those tasks.

The database handles it.

Even if you delete the user through a completely different application, the cascade still works.

B. ORM-level cascade
Now consider this relationship:
tasks: Mapped[list["Task"]] = relationship(
    back_populates="user",
    cascade="all, delete-orphan"
)
This tells SQLAlchemy how to manage related Python objects.

For example:
user = db.get(User, 1)

db.delete(user)
db.commit()

SQLAlchemy knows that the user has associated tasks through the ORM relationship.

With ORM cascade configured, SQLAlchemy can propagate the deletion to those related 
objects as part of its session operations.

The important difference is that SQLAlchemy manages the operation through its ORM, 
rather than relying exclusively on PostgreSQL's foreign key cascade.

"""

"""
----------------------- What does delete-orphan mean? ------------------------------------------

This is slightly different from ondelete="CASCADE".

Suppose you have:
user = db.get(User, 1)

task = user.tasks[0]

user.tasks.remove(task)

db.commit()

What should happen to the task?

Without delete-orphan, removing the task from the relationship doesn't necessarily delete the task. 
SQLAlchemy may instead try to set its user_id to NULL.

But your user_id is non-nullable.

With:
cascade="all, delete-orphan"
SQLAlchemy understands that a task removed from its parent's collection should be deleted from the database.

That's what orphan means here: a child object that is no longer associated with its parent.

If SQLAlchemy relies on database-level cascading rather than ORM deletion, it may not individually load or 
update every related Python object. This is why SQLAlchemy also offers passive_deletes=True for relationships 
when using database cascades.
"""

"""
---------------------------  what is back populates -----------------------------------------------------

Let's use your User and Task models.
1. Without back_populates
Imagine you define:

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)

    tasks: Mapped[list["Task"]] = relationship()


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    user: Mapped["User"] = relationship()

SQLAlchemy knows how to retrieve the tasks of a user and the user of a task.

But you haven't explicitly connected these two relationship attributes to each other.

2. With back_populates
Now consider:
class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user"
    )


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(primary_key=True)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))

    user: Mapped["User"] = relationship(
        back_populates="tasks"
    )

Notice:
- User.tasks says back_populates="user".
- Task.user says back_populates="tasks".
They refer to each other.

3. What practical difference does this make?
Suppose you create a user and a task:

user = User()
task = Task()

user.tasks.append(task)

Because the relationships are connected using back_populates, SQLAlchemy synchronizes both sides 
of the Python object relationship.

Conceptually:
user.tasks.append(task)

# SQLAlchemy also synchronizes:
task.user = user

Similarly
task.user = user

# SQLAlchemy synchronizes:
user.tasks.append(task)





1. User ↔ Task (One-to-Many)
A single user can have multiple tasks, but each task belongs to one user.

# User model
tasks: Mapped[list["Task"]] = relationship(
    back_populates="user",
    cascade="all, delete-orphan"
)

# Task model
user: Mapped["User"] = relationship(
    back_populates="tasks"
)

Notice:
- User.tasks → plural because it references multiple tasks.
- Task.user → singular because it references one user.


The takeaway: Name relationships from the perspective of the model they're defined on. Use a collection 
(list[...]) when multiple related objects are possible, and a singular object when only one is expected.

The reason is that Mapped[list["User"]] tells SQLAlchemy that a Task can be associated with multiple users.
But your actual database design says each task has only one user_id.

This creates a mismatch between your Python model and database relationship.

user: Mapped["User"] = relationship(back_populates="tasks")
This communicates:
- One task → One user.
- One user → Multiple tasks.    

tasks: Mapped[list["Task"]] = relationship(
    back_populates="user"
)

One User → Multiple Task objects → list["Task"]
One Task → One User object → "User"
"""


"""

                            Python's Literal and SQLAlchemy's Enum solve slightly different problems.

Let's compare.

1. Using Literal

from typing import Literal

StatusType = Literal["incomplete", "in_progress", "completed"]

class Task(Base):
    __tablename__ = "tasks"

    status: Mapped[StatusType] = mapped_column(
        default="incomplete",
        server_default="incomplete"
    )

Advantages:
- Simple to define.
- Good IDE autocomplete and static type checking.
- Adding or removing statuses doesn't require managing a PostgreSQL enum type.
- Works nicely with Pydantic.
However, Literal alone doesn't enforce valid values in PostgreSQL.

You should add:

CheckConstraint(
    "status IN ('incomplete', 'in_progress', 'completed')",
    name="ck_tasks_status"
)

2. Using SQLAlchemy Enum

from enum import Enum as PyEnum
from sqlalchemy import Enum

class StatusType(PyEnum):
    INCOMPLETE = "incomplete"
    IN_PROGRESS = "in_progress"
    COMPLETED = "completed"

Then

status: Mapped[StatusType] = mapped_column(
    Enum(StatusType),
    default=StatusType.INCOMPLETE
)

Advantages:
- Enforces allowed values at the database level when using a native database enum.
- Provides a proper Python enum object.
- Can be reused throughout your application.

Disadvantages:
- PostgreSQL creates a separate enum type.
- Adding and removing enum values requires database migrations.
- Removing or renaming values can be particularly cumbersome.
- SQLAlchemy's enum persistence defaults can store Python enum member names rather than 
their values, unless configured otherwise.



choose Python Enum + SQLAlchemy Enum (with native_enum=False) for most production applications 
because it gives you strong type safety in Python, centralized business logic, and painless database migrations.

While Literal + CheckConstraint enforces rules at the database level, it treats your values 
as raw strings in Python and makes evolving your schema harder.



# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Feature              | Literal + CheckConstraint                    | Python Enum + SQLAlchemy Enum                 |
# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Python Type Safety   | Good for static type checkers (mypy/Pyright),| Superior. Values are true objects             |
# |                      | but values remain raw strings at runtime.    | (Status.ACTIVE), preventing accidental        |
# |                      |                                              | string comparisons.                           |
# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Behavior & Methods   | None. Just plain strings.                    | High. You can attach helper methods, labels,  |
# |                      |                                              | or state-transition rules directly to Enum.   |
# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Database Enforcement | Enforced via a SQL CHECK constraint.         | Enforced via a CHECK constraint (if           |
# |                      |                                              | native_enum=False) or a DB ENUM type (if      |
# |                      |                                              | native_enum=True).                            |
# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Schema Migrations    | Adding a value requires dropping and         | Easy if native_enum=False (behaves like       |
# |                      | recreating the CHECK constraint.             | VARCHAR + CHECK). Painful if using native     |
# |                      |                                              | Postgres ENUMs.                               |
# +----------------------+----------------------------------------------+-----------------------------------------------+
# | Refactoring          | Renaming a value requires a global           | Instant and safe across your entire codebase  |
# |                      | find-and-replace on strings.                 | via IDE refactoring.                          |
# +----------------------+----------------------------------------------+-----------------------------------------------+






"""


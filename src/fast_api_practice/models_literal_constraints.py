from datetime import datetime
from typing import Literal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, func, text, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base

StatusType = Literal["incomplete", "in_progress", "completed"]

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)

    tasks: Mapped[list["Task"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

"""
--------------------------------  relationship --------------------------------------------------------------------------

user_id: Mapped[int] = mapped_column(
    ForeignKey("users.id", ondelete="CASCADE")
)

This establishes a databse-level foreign key relationship.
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
            "status IN ('incomplete', 'in_progress', 'completed')",
            name="ck_tasks_status",
        ),
        CheckConstraint("estimated_minutes > 0", name="ck_tasks_estimate_positive"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(255))
    estimated_minutes: Mapped[int]
    status: Mapped[StatusType] = mapped_column(
        server_default="incomplete", default="incomplete"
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
            back_populates="task", cascade="all, delete-orphan"
    )

"""
-----------------------------    CheckConstraint ------------------------------------------------------------------

While this is correct -> StatusType = Literal["incomplete", "in_progress", "completed"]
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

database might accept it.
With CheckConstraint, the database rejects invalid values.


"""


class TimeLog(Base):
    __tablename__ = "time_logs"

    __table_args__ = (
        # At most one open session (ended_at IS NULL) per task
        CheckConstraint(
            "ended_at IS NULL OR ended_at >= started_at",
            name="ck_time_logs_end_after_start",
        ),
        Index(
            "uq_one_open_session_per_task",
            "task_id",
            unique=True,
            postgresql_where=text("ended_at IS NULL"),
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True
    )
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ended_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), default=None
    )

    task: Mapped["Task"] = relationship(back_populates="time_logs")


from datetime import datetime, timezone
from sqlalchemy import select, func
from sqlalchemy.orm import Session, selectinload
from .. import models_enum, schemas

from ..routers.exceptions import (
    TaskAlreadyCompleted, TaskNotCompleted, TaskNotFound, 
    NoOpenSession, SessionAlreadyOpen, TaskCompletedNotEditable
)


def to_task_read(task: models_enum.Task) -> schemas.TaskRead:
    """
    This means:
    - task: models_enum.Task — The function expects an instance of your SQLAlchemy Task model as input.
    - -> schemas.TaskRead — The function is expected to return an instance of your Pydantic TaskRead model.
    """
    
    now = datetime.now(timezone.utc)
    total_seconds = 0.0
    is_running = False

    for log in task.time_logs:
        if log.ended_at is None:
            is_running = True
            end = now
        else:
            end = log.ended_at
        total_seconds += (end - log.started_at).total_seconds()

    return schemas.TaskRead(
        id=task.id,
        title=task.title,
        estimated_minutes=task.estimated_minutes,
        status=task.status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        total_minutes_worked=round(total_seconds / 60, 2),
        is_running=is_running,
    )

"""
This computes in Python from task.time_logs, which is simple and fine at your scale. Two things to watch:

N+1 queries on the list route. Accessing task.time_logs for each task triggers one query per task. Fix it 
by loading them up front with select(Task).options(selectinload(Task.time_logs)).

Open session counted up to now. I included it, which matches the "live total" option we discussed. If you'd 
rather count only closed sessions, drop the end = now branch.
"""

"""
The purpose of this code is to calculate the total time spent on a task, using its time logs.

(end - log.started_at).total_seconds()

Both end and log.started_at are Python datetime objects.

When you subtract two datetime objects, Python returns a timedelta object.

from datetime import datetime, timezone

start = datetime(2026, 12, 5, 10, 0, 0, tzinfo=timezone.utc)
end = datetime(2026, 12, 5, 11, 30, 0, tzinfo=timezone.utc)

difference = end - start

print(difference)

1:30:00

This means 1 hour and 30 minutes.

2. Why .total_seconds()?

The subtraction gives you a timedelta, not a number.

.total_seconds() converts that duration into a numerical value representing the entire duration in seconds.

print(difference.total_seconds())
5400.0

3. How does your loop calculate total_seconds?
Consider this example: a task has three time logs.

Log	        Started at	            Ended at	                Duration
1	        10:00	                10:30	                    1800 sec
2	        11:00	                11:45	                    2700 sec
3	        12:00	                Still running	            900 sec (assuming now = 12:15)

now = datetime.now(timezone.utc)
total_seconds = 0.0
is_running = False

for log in task.time_logs:
    if log.ended_at is None:
        is_running = True
        end = now
    else:
        end = log.ended_at

    total_seconds += (end - log.started_at).total_seconds()

First iteration: total_seconds = 0 + 1800
Second iteratoin: total_seconds = 1800 + 2700
Third iteration: total_seconds = 4500 + 900

total_seconds = 5400.0


Why use total_seconds() instead of seconds?
This is an important Python distinction.

A timedelta has both .seconds and .total_seconds().

Why use total_seconds() instead of seconds?
This is an important Python distinction.

A timedelta has both .seconds and .total_seconds().
from datetime import timedelta

duration = timedelta(days=1, hours=2)

print(duration.seconds)
print(duration.total_seconds())

7200
93600.0

.total_seconds() is a built-in method of Python's datetime.timedelta class.
don't need to define it or import it separately.

"""


# get all tasks
def list_user_tasks(
        db: Session,
        user_id: int,
        status_filter: models_enum.Status | None = None
) -> list[schemas.TaskRead]:
    stmt = (
        select(models_enum.Task)
        .where(models_enum.Task.user_id == user_id )
        .options(selectinload(models_enum.Task.time_logs))
        .order_by(models_enum.Task.created_at.desc())
    )
    if status_filter is not None:
        stmt = stmt.where(models_enum.Task.status == status_filter)

    return [to_task_read(t) for t in db.scalars(stmt).all()]


# The lookup filters by both id and user_id, so another user's task returns the same 404 as a 
# nonexistent one. It also eager-loads time_logs with selectinload, so to_task_read doesn't 
# trigger extra queries.



# gets the task of a user
def get_user_task(db: Session, task_id: int, user_id: int) -> models_enum.Task:
    """
    The part after -> is called a return type annotation (or return type hint).

    It means:

    The function is expected to return an instance of the models_enum.Task class.
    """
    
    
    """ Fetch the task if it belongs to this user; otherwise 404 """

    task = db.scalar(
        select(models_enum.Task)
        .where(models_enum.Task.user_id == user_id, models_enum.Task.id == task_id)
        .options(selectinload(models_enum.Task.time_logs)) # this is possible becuase Task and time_logs had a relationship
    )

    if task is None:
        raise TaskNotFound()

    return task

def _open_session(task: models_enum.Task):
    return next((log for log in task.time_logs if log.ended_at is None), None)

# No, it should take the task object, because the function doesn't query the database. It only looks at 
# sessions that are already loaded in memory.

# get_user_task fetched the task with selectinload(Task.time_logs), so task.time_logs is already a Python 
# list of TimeLog objects. The function scans that list and returns the first one whose ended_at is None, 
# or None if there isn't one. That's why every action function calls get_user_task first and then passes 
# the result in.

# What changes if you pass task_id instead

# The function would have to run its own query:
# def _open_session(db, task_id):
#     return db.scalar(
#         select(models_enum.TimeLog)
#         .where(models_enum.TimeLog.task_id == task_id,
#                models_enum.TimeLog.ended_at.is_(None))
#     )

# That also works, and it's a real option, but it costs an extra database round trip for data you already loaded. 
# It also has a subtle problem: after you append a new session in Python but before the commit, the in-memory list 
# and the database disagree, so the two versions could give different answers within the same function.

# So the rule here is: pass the object when the data is already loaded, and pass an id when the function needs to 
# fetch it.

# How do we know that get_user_task is always executed when this is executed
# We don't know it automatically. Nothing in Python enforces it. It holds only because of how the code is organized:

#  _open_session is private (the leading underscore means "internal helper, not for outside use"), and every public 
# service function calls get_user_task first and passes its result in. That's a convention, not a guarantee.

# What would go wrong if someone broke the convention

# Suppose someone later calls it with a task fetched without eager loading, for example db.get(Task, 5):

# task.time_logs would trigger a lazy load. That still works and returns correct data, just with an extra query. 
# So the failure is mild, not a crash.

# The bigger risk is the ownership check. If a new function fetched a task by id alone and never went 
# through get_user_task, it would skip the user_id filter, and one user could act on another's task. 
# That's the real reason to funnel every lookup through one function.

# Ways to make the rule hard to break

# Type hints. Annotate the parameter as task: models_enum.Task. The function can't be called with a bare id without 
# your editor or a type checker (mypy, Pyright) complaining. This is cheap and catches the most likely mistake.

# Keep it private and local. The underscore plus keeping it in task_service.py means routers never call it directly. 
# Routers only call start_task, pause_task and so on, each of which starts with get_user_task.

# Make the public functions the only entry points. Routers should never run their own select(Task) for action routes. 
# If every route goes through the service, the ownership check can't be skipped.

# Tests. A test like "user B calls start on user A's task and gets 404" fails immediately if anyone bypasses the 
# lookup. For security rules, tests are the strongest guard, because they catch mistakes that conventions can't.

#  Defensive assertion (optional). If you want the helper to refuse bad input loudly

# next() is a Python built-in function that retrieves the next item from an iterator. It is commonly used with 
# generators, but it isn't limited to generators.

# (log for log in task.time_logs if log.ended_at is None) --> it is a generator expression
# It Iterates over task.time_logs, Checks whether log.ended_at is None. Yields only those logs that satisfy 
# the condition.
# What does next() do? --> Syntax next(iterator, default)
# It retrieves the next available item from the iterator.

# next((log for log in task.time_logs if log.ended_at is None), None)
# It means:
# - Find the first log satisfying the condition.
# - Return that log immediately.
# - If no matching log exists, return None.

# The key distinction:
# - Generator: can produce multiple values, one at a time.
# - next(): retrieves just one value per call.
# - Your function: calls next() only once, so it returns only the first matching log.

def start_task(db: Session, task_id, user_id):
    task = get_user_task(db, task_id, user_id)

    if task.status == models_enum.Status.COMPLETED:
        raise TaskAlreadyCompleted
    if _open_session(task):
        raise SessionAlreadyOpen

    task.time_logs.append(models_enum.TimeLog(started_at=func.now()))

    # models_enum.TimeLog(started_at=func.now()) creates a new row object
    """
    This calls the class like a constructor, passing started_at as a keyword argument. It builds one
    new TimeLog instance whose started_at will be filled by the database with now() when the
    INSERT runs. append attaches it to the task's time_logs list, which also sets its task_id
    automatically through the relationship. That's the "insert a new session" step.
    """

    # models_enum.TimeLog.started_at = func.now() would break the model
    """
    Here TimeLog.started_at is the class attribute, the mapped column definition shared by every
    TimeLog row. Assigning to it replaces the column definition with a SQL expression. It doesn't
    create any row, and it corrupts the mapping for the whole application (queries and inserts would
    behave unpredictably, or fail at import time). Assigning to a class attribute is never how you 
    set a value on a row.

    Expression	                            What it touches
    TimeLog(started_at=...)	                One new row (an instance)
    some_log.started_at = ...	            One existing row's value (instance attribute)
    TimeLog.started_at = ...	            The column definition for the entire class (almost never what you want)

    This is also why pause_task writes session.ended_at = func.now(): session is a specific TimeLog instance, 
    so you're setting that one row's value.

    You'll use the class attribute form only when reading it in a query, such as .where(TimeLog.ended_at.is_(None)), 
    where you're referring to the column itself rather than a row's value.


    One thing to watch with func.now()
    Assigning func.now() to an attribute means the value is a SQL expression until the flush, and
    after commit() the attribute is expired and reloaded on next access. That's why the service calls
    db.refresh(task) afterwards. If you ever read log.started_at before the commit, you'd get
    the expression object, not a datetime. Keep any such reads after the commit.

    Assigning func.now() to an attribute means the value is a SQL expression until the flush, and after 
    commit() the attribute is expired and reloaded on next access. That's why the service calls db.refresh(task) 
    afterwards. If you ever read log.started_at before the commit, you'd get the expression object, not a datetime. 
    Keep any such reads after the commit.
    """

    # task.time_logs is not a plain TimeLog object. It is a relationship collection, and for a list[...] relationship 
    # SQLAlchemy gives you a list-like object that supports append, remove, extend, iteration, len(), and indexing. 

    """
    What it actually is

    You declared the relationship as:
    
    time_logs: Mapped[list["TimeLog"]] = relationship(back_populates="task", cascade="all, delete-orphan")
    The list[...] annotation tells SQLAlchemy to use a list collection. At runtime, task.time_logs is an InstrumentedList, 
    a subclass of Python's list that watches for changes. When you call append, it does two things beyond a normal list:

    1. Tracks the change. The session notices a new child was added and will INSERT it at the next flush or commit. 
    Thanks to cascade="all", the new TimeLog is added to the session automatically, so you don't need db.add(...) for it.

    2. Syncs the other side. Through back_populates, it sets new_log.task = task, and at flush time it fills in task_id 
    for you. That's why the TimeLog(...) in the service never sets task_id explicitly.
    """

    """
    relationship() is not a column
    task.time_logs and time_log.task are Python-level attributes created by the two relationship() declarations. 
    They never become columns or appear in migrations. SQLAlchemy builds them from the foreign key:
    """

    task.status = models_enum.Status.IN_PROGRESS

    db.commit()
    db.refresh(task)
    return task

def pause_task(db: Session, task_id, user_id):
    task = get_user_task(db,task_id, user_id)
    session = _open_session(task)

    if session is None:
        raise NoOpenSession()

    session.ended_at = func.now()

    db.commit()
    db.refresh(task)
    return task

def complete_task(db: Session, task_id, user_id):
    task = get_user_task(db, task_id, user_id)
    session = _open_session(task)

    if task.status == models_enum.Status.COMPLETED:
        return TaskAlreadyCompleted()

    if session:
        session.ended_at = func.now()

    task.status = models_enum.Status.COMPLETED
    task.completed_at = func.now()

    db.commit()
    db.refresh(task)
    return task

def reopen_task(db, task_id, user_id):
    task = get_user_task(db, task_id, user_id)
    if task.status != models_enum.Status.COMPLETED:
        raise TaskNotCompleted()

    task.status = models_enum.Status.IN_PROGRESS
    task.completed_at = None
    db.commit()
    db.refresh(task)
    return task

"""
Two simultaneous start requests could both pass the _open_session check; the partial unique index then rejects 
the second one with an IntegrityError. Catch it in start_task and raise SessionAlreadyOpen so that race returns 
a 409 rather than a 500.

"""

def update_task(db, task_id, user_id, estimated_minutes):
    task = get_user_task(db, task_id, user_id)
    if task.status == models_enum.Status.COMPLETED:
        raise TaskCompletedNotEditable()

    task.estimated_minutes = estimated_minutes
    db.commit()
    db.refresh(task)
    return task


def delete_task(db, task_id, user_id):
    task = get_user_task(db, task_id, user_id)
    db.delete(task)
    db.commit()

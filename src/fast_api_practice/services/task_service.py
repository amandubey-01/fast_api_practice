from datetime import UTC, datetime

from psycopg.errors import UniqueViolation
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from ..exceptions import (
    NoOpenSession,
    SessionAlreadyOpen,
    TaskAlreadyCompleted,
    TaskCompletedNotEditable,
    TaskNotCompleted,
    TaskNotFound,
)
from ..models import Status, Task, TimeLog
from ..schemas import TaskCreate, TaskRead


def _to_task_read(task: Task, now: datetime) -> TaskRead:
    total_seconds = sum(
        ((log.ended_at or now) - log.started_at).total_seconds()
        for log in task.time_logs
    )
    return TaskRead(
        id=task.id,
        title=task.title,
        estimated_minutes=task.estimated_minutes,
        status=task.status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        total_minutes_worked=round(total_seconds / 60, 2),
        is_running=_find_open_log(task) is not None,
    )


def _find_open_log(task: Task) -> TimeLog | None:
    return next((log for log in task.time_logs if log.ended_at is None), None)


def _get_owned_task(
    db: Session, task_id: int, user_id: int, *, for_update: bool = False
) -> Task:
    statement = (
        select(Task)
        .where(Task.id == task_id, Task.user_id == user_id)
        .options(selectinload(Task.time_logs))
    )
    if for_update:
        # Serialize state transitions before loading the task's work sessions.
        statement = statement.with_for_update()

    task = db.scalar(statement)
    if task is None:
        raise TaskNotFound()
    return task


def _save_task(db: Session, task: Task) -> TaskRead:
    db.flush()
    response = _to_task_read(task, datetime.now(UTC))
    db.commit()
    return response


def create_task(db: Session, user_id: int, payload: TaskCreate) -> TaskRead:
    task = Task(
        title=payload.title,
        estimated_minutes=payload.estimated_minutes,
        user_id=user_id,
        time_logs=[],
    )
    db.add(task)
    return _save_task(db, task)


def list_user_tasks(
    db: Session, user_id: int, status_filter: Status | None = None
) -> list[TaskRead]:
    statement = (
        select(Task)
        .where(Task.user_id == user_id)
        .options(selectinload(Task.time_logs))
        .order_by(Task.created_at.desc())
    )
    if status_filter is not None:
        statement = statement.where(Task.status == status_filter)

    tasks = db.scalars(statement).all()
    now = datetime.now(UTC)
    return [_to_task_read(task, now) for task in tasks]


def get_user_task(db: Session, task_id: int, user_id: int) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id)
    return _to_task_read(task, datetime.now(UTC))


def start_task(db: Session, task_id: int, user_id: int) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    if task.status == Status.COMPLETED:
        raise TaskAlreadyCompleted()
    if _find_open_log(task) is not None:
        raise SessionAlreadyOpen()

    task.time_logs.append(TimeLog(started_at=func.statement_timestamp()))
    task.status = Status.IN_PROGRESS
    try:
        return _save_task(db, task)
    except IntegrityError as exc:
        db.rollback()
        if (
            isinstance(exc.orig, UniqueViolation)
            and exc.orig.diag.constraint_name == "uq_one_open_session_per_task"
        ):
            raise SessionAlreadyOpen() from exc
        raise


def pause_task(db: Session, task_id: int, user_id: int) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    open_log = _find_open_log(task)
    if open_log is None:
        raise NoOpenSession()

    open_log.ended_at = func.statement_timestamp()
    return _save_task(db, task)


def complete_task(db: Session, task_id: int, user_id: int) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    if task.status == Status.COMPLETED:
        raise TaskAlreadyCompleted()

    # Use one database timestamp for completion and the final work session.
    completed_at = db.execute(select(func.statement_timestamp())).scalar_one()
    open_log = _find_open_log(task)
    if open_log is not None:
        open_log.ended_at = completed_at
    task.status = Status.COMPLETED
    task.completed_at = completed_at
    return _save_task(db, task)


def reopen_task(db: Session, task_id: int, user_id: int) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    if task.status != Status.COMPLETED:
        raise TaskNotCompleted()

    task.status = Status.IN_PROGRESS
    task.completed_at = None
    return _save_task(db, task)


def update_task(
    db: Session, task_id: int, user_id: int, estimated_minutes: int
) -> TaskRead:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    if task.status == Status.COMPLETED:
        raise TaskCompletedNotEditable()

    task.estimated_minutes = estimated_minutes
    return _save_task(db, task)


def delete_task(db: Session, task_id: int, user_id: int) -> None:
    task = _get_owned_task(db, task_id, user_id, for_update=True)
    db.delete(task)
    db.commit()

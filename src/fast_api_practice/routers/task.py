from typing import Annotated

from fastapi import APIRouter, Query, status

from ..dependencies import CurrentUser, DatabaseSession
from ..models import Status
from ..schemas import TaskCreate, TaskRead, TaskUpdate
from ..services import task_service

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=TaskRead)
def create_task(task: TaskCreate, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.create_task(db, current_user.id, task)


@router.get("", response_model=list[TaskRead])
def list_tasks(
    db: DatabaseSession,
    current_user: CurrentUser,
    status_filter: Annotated[Status | None, Query(alias="status")] = None,
) -> list[TaskRead]:
    return task_service.list_user_tasks(db, current_user.id, status_filter)


@router.get("/{task_id}", response_model=TaskRead)
def get_task(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.get_user_task(db, task_id, current_user.id)


@router.post("/{task_id}/start", response_model=TaskRead)
def start(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.start_task(db, task_id, current_user.id)


@router.post("/{task_id}/pause", response_model=TaskRead)
def pause(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.pause_task(db, task_id, current_user.id)


@router.post("/{task_id}/complete", response_model=TaskRead)
def complete(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.complete_task(db, task_id, current_user.id)


@router.post("/{task_id}/reopen", response_model=TaskRead)
def reopen(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> TaskRead:
    return task_service.reopen_task(db, task_id, current_user.id)


@router.patch("/{task_id}", response_model=TaskRead)
def update(
    task_id: int, payload: TaskUpdate, db: DatabaseSession, current_user: CurrentUser
) -> TaskRead:
    return task_service.update_task(
        db, task_id, current_user.id, payload.estimated_minutes
    )


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(task_id: int, db: DatabaseSession, current_user: CurrentUser) -> None:
    task_service.delete_task(db, task_id, current_user.id)

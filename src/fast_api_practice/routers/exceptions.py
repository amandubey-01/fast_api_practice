from fastapi import Request, status
from fastapi.responses import JSONResponse

from ..exceptions import (
    NoOpenSession,
    SessionAlreadyOpen,
    TaskAlreadyCompleted,
    TaskCompletedNotEditable,
    TaskError,
    TaskNotCompleted,
    TaskNotFound,
)

_TASK_ERRORS = {
    TaskNotFound: (status.HTTP_404_NOT_FOUND, "Task not found"),
    TaskAlreadyCompleted: (status.HTTP_409_CONFLICT, "Task is already completed"),
    TaskNotCompleted: (status.HTTP_409_CONFLICT, "Task is not completed"),
    SessionAlreadyOpen: (status.HTTP_409_CONFLICT, "A work session is already running"),
    NoOpenSession: (status.HTTP_409_CONFLICT, "No work session is running"),
    TaskCompletedNotEditable: (
        status.HTTP_409_CONFLICT,
        "Completed tasks cannot be edited",
    ),
}


async def task_error_handler(_request: Request, exc: TaskError) -> JSONResponse:
    status_code, detail = _TASK_ERRORS[type(exc)]
    return JSONResponse(status_code=status_code, content={"detail": detail})

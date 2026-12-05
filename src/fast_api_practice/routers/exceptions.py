from fastapi import Request
from fastapi.responses import JSONResponse


# custom exceptions
class TaskError(Exception):
    """ Base class for business-rule violations on tasks. """

class TaskNotFound(TaskError):
    pass

class TaskAlreadyCompleted(TaskError):
    pass

class TaskNotCompleted (TaskError):
    pass 

class SessionAlreadyOpen(TaskError):
    pass

class NoOpenSession(TaskError):
    pass

# editing the estimate of a completed task would distort the efficiency stats, so it gets its own error:
class TaskCompletedNotEditable(TaskError):
    pass

# A shared base class TaskError lets you catch everything with one handler and map subclasses to 
# status codes in one place.




STATUS_MAP = {
    TaskNotFound: 404,
    TaskAlreadyCompleted: 409,
    TaskNotCompleted: 409,
    SessionAlreadyOpen: 409,
    NoOpenSession: 409,
    TaskCompletedNotEditable: 409,
}

MESSAGES = {
    TaskNotFound: "Task not found",
    TaskAlreadyCompleted: "Task is already completed",
    TaskNotCompleted: "Task is not completed",
    SessionAlreadyOpen: "A work session is already running",
    NoOpenSession: "No work session is running",
    TaskCompletedNotEditable: "Completed tasks cannot be edited"
}

# Exception handler
async def task_error_handler(request: Request, exc: TaskError):
    return JSONResponse(
        status_code=STATUS_MAP[type(exc)],
        content={"detail": MESSAGES[type(exc)]},
    )
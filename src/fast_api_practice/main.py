from fastapi import FastAPI

from .exceptions import TaskError
from .routers import auth, task, user
from .routers.exceptions import task_error_handler

app = FastAPI()
app.add_exception_handler(TaskError, task_error_handler)


@app.get("/", response_model=None)
def health() -> dict[str, str]:
    return {"message": "Welcome to my arena!!"}


app.include_router(user.router)
app.include_router(auth.router)
app.include_router(task.router)

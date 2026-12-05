from fastapi import FastAPI
from .routers import task, user, auth
from .routers.exceptions import TaskError, task_error_handler

app = FastAPI()

app.add_exception_handler(TaskError, task_error_handler)

# health status
@app.get("/")
def health():
    return {"message": "Welcome !!"}

# routes - tasks, users, timelog

app.include_router(user.router)
app.include_router(auth.router)
app.include_router(task.router)
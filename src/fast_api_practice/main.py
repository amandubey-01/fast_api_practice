from fastapi import FastAPI
from .routers import task, user

app = FastAPI()



# health status
@app.get("/")
def health():
    return {"message": "Welcome !!"}

# routes - tasks, users, timelog

app.include_router(user.router)
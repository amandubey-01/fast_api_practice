from fastapi import FastAPI


app = FastAPI()



# health status
@app.get("/")
def health():
    return {"message": "Welcome !!"}

# routes - tasks, users, timelog
# models - tasks, users, timelog,
# schemas - 

# required - postgre driver, sqlalchemy, alembic
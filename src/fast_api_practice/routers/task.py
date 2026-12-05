# create task - > title, estimated_minutes, user's  info (user.id)
# view tasks -> since we assume there is a single user, doesn't matter if we filter by user.id or not, still filter by it
# change status -> this is most active function I guess. It has a lot of communication with time_logs
# delete task -> remove task -> it also remove all the associated time_logs to it.
# update task -> we want to keep the title same, but estimated_minutes can be updated as prior estiamte may fail

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import select

from ..database import get_db
from .. import schemas, dependencies, models_enum
from ..services.task_service import *

router = APIRouter(prefix="/tasks", tags=["Tasks"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=schemas.TaskRead)
def create_task(
    task: schemas.TaskCreate,
    db: Session = Depends(get_db),
    current_user: models_enum.User = Depends(dependencies.get_current_user)
):
    new_task = models_enum.Task(
        title=task.title,
        estimated_minutes =task.estimated_minutes,
        user_id=current_user.id
    )

    db.add(new_task)
    db.commit()
    db.refresh(new_task)
    return to_task_read(new_task)


@router.get("", response_model=list[schemas.TaskRead])
def list_tasks(
    status_filter: models_enum.Status | None = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: models_enum.User = Depends(dependencies.get_current_user),
):
    return list_user_tasks(db, current_user.id, status_filter)

# The status query parameter would shadow FastAPI's status module inside the function, so I named 
# the variable status_filter and used alias="status". Clients still call GET /tasks?status=in_progress, 
# and an invalid value gets a 422 automatically because it's typed as your enum.

@router.get("/{task_id}", response_model=schemas.TaskRead)
def get_task(
    task_id: int,
    current_user: models_enum.User = Depends(dependencies.get_current_user),
    db: Session = Depends(get_db),
):
    return to_task_read(get_user_task(db, task_id, current_user.id))

# start, pause, complete, reopen --> we will keep them in this router only. A router file groups routes by resource,
#  and start, pause, complete and reopen are all actions on a task, with the same prefix (/tasks/{task_id}/...),
# the same auth dependency and the same response model. A separate file would only make sense if the group had its own 
# prefix or its own concern (like /auth or /users).

# What gets separated is the logic, not the routes:
# routers/tasks.py       # all /tasks routes, thin: call service, convert exceptions
# task_service.py        # start_task, pause_task, complete_task, reopen_task + helpers
# exceptions.py          # plain exception classes


# start task
@router.post("/{task_id}/start", response_model=schemas.TaskRead)
def start(task_id: int, db: Session = Depends(get_db),
          current_user = Depends(dependencies.get_current_user)):
    return to_task_read(start_task(db, task_id, current_user.id))

# pause task
@router.post("/{task_id}/pause", response_model=schemas.TaskRead)
def pause(task_id: int, db: Session = Depends(get_db),
          current_user = Depends(dependencies.get_current_user)):
    return to_task_read(pause_task(db, task_id, current_user.id))

# complete task
@router.post("/{task_id}/complete", response_model=schemas.TaskRead)
def complete(task_id: int, db: Session = Depends(get_db),
          current_user = Depends(dependencies.get_current_user)):
    return to_task_read(complete_task(db, task_id, current_user.id))

# reopen task
@router.post("/{task_id}/reopen", response_model=schemas.TaskRead)
def reopen(task_id: int, db: Session = Depends(get_db),
          current_user = Depends(dependencies.get_current_user)):
    return to_task_read(reopen_task(db, task_id, current_user.id))


@router.patch("/{task_id}", response_model=schemas.TaskRead)
def update(
    task_id: int,
    payload: schemas.TaskUpdate,
    db: Session = Depends(get_db),
    current_user: models_enum.User = Depends(dependencies.get_current_user),
):
    task = update_task(db, task_id, current_user.id, payload.estimated_minutes)
    return to_task_read(task)


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    task_id: int,
    db: Session = Depends(get_db),
    current_user: models_enum.User = Depends(dependencies.get_current_user),
):
    delete_task(db, task_id, current_user.id)

















# -----------------       this is also the way but the above one is the preferred one. -------------------------------

# @router.post("", status_code = status.HTTP_201_CREATED, response_model = schemas.TaskRead)
# def create_task(
#     task: schemas.TaskCreate, 
#     db: Session = Depends(get_db),
#     current_user: models_enum.User = Depends(dependencies.get_current_user)
# ):
#     # if current_user is None:
#     #     raise HTTPException(
#     #         status_code=status.HTTP_403_FORBIDDEN,
#     #         detail="You are not authorized to access it",
#     #         headers={"WWW-Authenticate": "Bearer"}
#     #     )
#     """
#     The if current_user is None block is dead code. 
#     get_current_user already raises a 401 if the token is bad or the user is gone, and it never returns None. 
#     If you did want to keep a check, 403 would be the wrong code anyway (401 means "not authenticated").
#     """

#     # new_task = models_enum.Task(**task.model_dump(), user_id = current_user.id)

#     new_task = models_enum.Task(
#         title = task.title,
#         estimated_minutes = task.estimated_minutes,
#         user_id = current_user.id,
#     )

#     # try:
#     #     db.add(new_task)
#     #     db.commit()
#     # except IntegrityError as e :
#     #     db.rollback()
#     #     raise HTTPException(
#     #         status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
#     #         detail="Bad input"
#     #     )

#     """
#     The IntegrityError handler is misleading.
#     What could fail here?

#     estimated_minutes <= 0 is already rejected by Field(gt=0) with a 422 before your code runs, and the user exists
#     because the token resolved to them. The only way to hit an IntegrityError is something unexpected, such as the 
#     user being deleted between authentication and insert, and "Bad input" would hide that. Let unexpected database 
#     errors surface as a 500 so you notice them, and drop the try/except. (Keep db.rollback() handling to FastAPI's 
#     session dependency if you wrap get_db in a try/finally.)
#     """

#     # db.add(new_task)
#     # db.commit()
#     # db.refresh(new_task)
#     # return new_task
#     # TaskRead requires total_minutes_worked and is_running, which aren't attributes on the Task ORM object. 
#     # Returning new_task directly will fail response validation. For a brand-new task the values are known 
#     # (no sessions yet), so build the response explicitly:

#     try:
#         db.add(new_task)
#         db.flush()
#         db.refresh(new_task)

#         response = schemas.TaskRead(
#             id=new_task.id,
#             title=new_task.title,
#             estimated_minutes=new_task.estimated_minutes,
#             status=new_task.status,
#             created_at=new_task.created_at,
#             completed_at=new_task.completed_at,
#             total_minutes_worked=0,
#             is_running=False,
#         )

#         # here the commit happens after the response is validated agaisnt the shcema,
#         # Instead of db.commit() immediately after db.add(), we can use db.flush().
#         #  db.flush() can be rolled back data is inserted but the changes aren't saved permanently,
#         # while db.commit() once successfully runs can't be rolled back.
#         # flush
#         db.commit()
#         return response

#     except Exception:
#         db.rollback()
#         raise
    
#     return response
    # Since you'll build this same response in many routes (get, start, pause, complete), put it in one helper 
    # that takes a task and computes the two derived fields from its time_logs. Don't repeat it by hand in each route.

    # One check on status: new_task.status is a Status enum member after refresh, and TaskRead.status should be typed 
    # as that same Status enum (imported from one shared place), so Pydantic accepts it and serializes it as "incomplete".


# """
# What I called a bad habit was two things in the user route:

# Mutating the schema object (user.password = hashed_password), which leaves a field named 
# "password" holding a hash.
# Passing **model_dump() when the schema's field names didn't match the columns (password 
# vs password_hash), which caused the TypeError.

# In create_task, neither applies. I don't modify task; I only read from it. And title and 
# estimated_minutes match the columns exactly, so nothing needs translating. That's the 
# exception I described when you asked about this: **model_dump() is fine when the schema's 
# fields map one-to-one onto columns, need no transformation, and contain nothing the client 
# shouldn't control. TaskCreate qualifies, and user_id is added separately, outside the dict, from the token.

# But your instinct is also reasonable. Explicit construction is the safer default, and it costs one extra line:

# The trade-off is about future change:

# With **model_dump(), if someone later adds a field to TaskCreate that isn't a column (say tags), 
# it breaks with a TypeError. Worse, if they add one that is a column the client shouldn't control (say status), 
# it would silently flow into the database.

# With explicit construction, adding a schema field does nothing until someone deliberately wires it in.
# """

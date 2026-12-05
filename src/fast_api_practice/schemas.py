"""
Pydantic models are the contract at the API boundary, so they're driven by what each route receives and returns, 
not by the database tables. The SQLAlchemy models describe how data is stored; Pydantic models describe how data 
is exchanged. They overlap a lot, but they are deliberately separate.

The process

List your routes (these come straight from your verbs).
For each route, ask two questions: what does the client send? and what does the client get back?
Create a Pydantic model for each distinct answer, and reuse where they genuinely match.

Why not just reuse the table shape?

Because input and output differ from storage:

Input must not include things the server controls: id, created_at, completed_at, status on creation. If a client 
could send those, they could forge them.

Output often includes things that aren't columns at all, such as total_minutes_worked or efficiency 
(our derived values), and it should exclude anything private.

Updates are usually partial, so fields become optional.

Mapping your routes to models

Mapping your routes to models

Route	                            Input model	                                                Output model
POST /tasks (add)	                TaskCreate: title, estimated_minutes	                    TaskRead
GET /tasks (view)	                none (user comes from auth or query)	                    list[TaskRead]
POST /tasks/{id}/start	            none (id is in the path)	                                TaskRead or TimeLogRead
POST /tasks/{id}/pause	            none	                                                    TimeLogRead
POST /tasks/{id}/complete	        none	                                                    TaskRead
POST /users	UserCreate:             name, email	                                                UserRead


Notice that start, pause, and complete take no body. The action is the URL, and the server supplies the 
timestamps. That's the "never accept ended_at from the client" rule from earlier, enforced by design.
"""

from datetime import datetime
from .models_enum import Status
from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserCreate(BaseModel):
    name: str = Field(min_length=1)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)

class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr

class TaskCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    estimated_minutes: int = Field(gt=0)

class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    estimated_minutes: int
    status: Status
    created_at: datetime
    completed_at: datetime|None
    total_minutes_worked: float # derived, not a column
    is_running: bool # derived from open session

class TaskUpdate(BaseModel):
    estimated_minutes: int = Field(gt=0)


    """
    Key points
    from_attributes=True lets Pydantic read directly from SQLAlchemy objects, so you can return ORM rows from a route.

    Field(gt=0) duplicates the database CHECK on purpose. Pydantic gives the client a friendly 422 error; the CHECK 
    is the safety net if something bypasses the API.

    Derived fields like total_minutes_worked aren't attributes on the Task ORM object. You either compute them in 
    the route and build the response model yourself, or expose them as @property/hybrid properties on the ORM class. 
    Decide this when you write the queries.

    Naming convention: Create for input, Read for output, Update for partial changes. Consistent names keep 
    the codebase readable.
    
    """

    # shouldn't TaskCreate have a status too, I mean though default is incomplete but we need to change it right
    """ 
    Not on TaskCreate, no. The "we need to change it" part is real, but it belongs to different routes, 
    not to creation.

Why creation shouldn't accept status
    A new task always starts as incomplete. That's a rule of the system, not a choice the client makes. 
    If TaskCreate accepted status, a client could create a task that is already completed with no completed_at 
    and no TimeLog rows, which is exactly the inconsistent state we've been designing against. Keeping it out 
    of the input model makes that impossible by construction.

Where status changes actually happen
    In our design, status is a consequence of actions, not a field the client sets directly:

    Action	                                Status result

    POST /tasks	                            incomplete (server default)
    POST /tasks/{id}/start	                in_progress
    POST /tasks/{id}/pause	                stays in_progress
    POST /tasks/{id}/complete	            completed, plus completed_at
    POST /tasks/{id}/reopen	                back to in_progress


    Each route changes status and the related data (sessions, timestamps) together, in one transaction. 
    That's the benefit of verb-style routes.

The alternative, and why I'd avoid it
    You could instead expose a generic PATCH /tasks/{id} with TaskUpdate(status=...). It looks simpler, 
    but then the client can jump from incomplete straight to completed, skipping the sessions, or set 
    completed without completed_at. You'd have to re-implement all the validation inside that one endpoint. 
    Action routes keep each rule in one place.

What you'd put in TaskUpdate instead
    If you later add editing, it should cover only fields the client legitimately owns:
    class TaskUpdate(BaseModel):
        title: str | None = Field(default=None, min_length=1, max_length=200)
        estimated_minutes: int | None = Field(default=None, gt=0)
        
    Status stays out of it, for the same reason.

One small exception worth knowing
    If you ever need to create tasks in bulk from an import, that would be a separate internal path with 
    its own model, not the public TaskCreate.

    """

# So the rule of thumb: input models contain only what the client is allowed to decide. Title and estimate 
# are the client's decisions; status is the server's.

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

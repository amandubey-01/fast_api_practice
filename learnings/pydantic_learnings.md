```python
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

class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

```
from_attributes=True is only needed when Pydantic has to read from an ***object with attributes*** (like a SQLAlchemy model) instead of a dict or keyword arguments.


| Model | Built from | Needs `from_attributes=True`? |
| :--- | :--- | :--- |
| `Token` | `schemas.Token(access_token=...)`, you pass keyword arguments yourself | No |
| `UserCreate`, `TaskCreate` | Parsed from the request JSON, which is a dict | No |
| `UserRead` | Returned straight from a route as a `User` ORM object | Yes |
| `TaskRead` | Same, built from a `Task` ORM object | Yes |

So the rule is about where the data comes from, not about being a response_model. Token is a response model, but you construct it explicitly, so it doesn't need the config.

## What happens without it

If a route returns an ORM object and the response model lacks from_attributes=True, FastAPI raises a validation error, because Pydantic tries to treat the object as a dict and can't. That's the failure you'd see if you forgot it on UserRead.

**Two details**

- It's harmless to add elsewhere, just unnecessary. Some people put it on a shared base class (class ORMModel(BaseModel): model_config = ConfigDict(from_attributes=True)) and inherit all the Read models from it. That's a reasonable convention, as long as input models like UserCreate don't inherit from it.

- You can avoid it entirely by building the response yourself, e.g. UserRead(id=u.id, name=u.name, email=u.email). That's what you'll likely do for TaskRead, since fields like total_minutes_worked and is_running aren't attributes on the ORM object anyway and need to be computed.
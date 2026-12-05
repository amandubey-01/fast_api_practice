
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .models import Status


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
    completed_at: datetime | None
    total_minutes_worked: float
    is_running: bool


class TaskUpdate(BaseModel):
    estimated_minutes: int = Field(gt=0)


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"

from fastapi import APIRouter, HTTPException, status
from psycopg.errors import UniqueViolation
from sqlalchemy.exc import IntegrityError

from ..dependencies import DatabaseSession
from ..models import User
from ..schemas import UserCreate, UserRead
from ..security import hash_password

router = APIRouter(prefix="/users", tags=["Users"])


@router.post("", status_code=status.HTTP_201_CREATED, response_model=UserRead)
def create_user(user: UserCreate, db: DatabaseSession) -> UserRead:
    new_user = User(
        name=user.name,
        email=user.email.lower(),
        password_hash=hash_password(user.password),
    )
    try:
        db.add(new_user)
        db.flush()
        response = UserRead.model_validate(new_user)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if (
            isinstance(exc.orig, UniqueViolation)
            and exc.orig.diag.constraint_name == "ix_users_email"
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Email already exists"
            ) from exc
        raise
    return response

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session
from .database import get_db
from . import models_enum
from .config import settings

oath2_scheme = OAuth2PasswordBearer(tokenUrl="/auth/login")


def get_current_user(token: str = Depends(oath2_scheme), 
                     db: Session = Depends(get_db)
                    ) -> models_enum.User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired token",
        headers={"WWW-Authenticate": "Bearer"}
    )

    try:
        payload = jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise credentials_error
    # jwt.decode checks the signature and the exp claim for you. Always pass algorithms=[...] explicitly; 
    # never let the token choose its own algorithm.
    
    user = db.get(models_enum.User, user_id)
    if user is None: # e.g. user deleted after the token was issued
        raise credentials_error
    return user

    """
    db.get() is a method of the SQLAlchemy ORM Session class. It is used to retrieve a single record 
    from a database table using its primary key.

    Syntax:    db.get(Model, primary_key_value)
    For example:     user = db.get(models.User, 5)

    Here:
    - db — SQLAlchemy Session object.
    - models.User — ORM model representing the users table.
    - 5 — primary key value of the user.

    equivalent to SELECT * FROM users WHERE id = 5;

    If the user exists, it returns a User ORM object. Otherwise, it returns None.


    db.get() vs db.scalar()
    user = db.scalar(
        select(models.User).where(models.User.id == 5)
    )

    or 

    user = db.get(models.User, 5)

    Feature	                                   db.get()	                                db.scalar() with select()
    Search by primary key	                    Yes	                                    Yes
    Search by other columns                 	No	                                    Yes
    Multiple conditions	                        No	                                    Yes
    Checks session identity map first	        Yes	                                    Normally executes a query
    Returns None if not found	                Yes	                                    Yes

    remember db.get(models, primary_key)

    In login we used email to filter which is not a primary_key.

    Additional advantage of db.get()
    user1 = db.get(models.User, 5)
    user2 = db.get(models.User, 5)

    If the object is already present in the session's identity map and has not expired, 
    the second call retrieves the existing object without executing another SQL query.
    """
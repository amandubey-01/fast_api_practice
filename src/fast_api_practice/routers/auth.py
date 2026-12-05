from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session
from sqlalchemy import select
from ..database import get_db
from ..security import hash_password, create_token, verify_password
from .. import models_enum, schemas

router = APIRouter(
    prefix="/auth",
    tags=["Auth"]
)

# Verified against when the email doesn't exist, so both failure paths take similar time
_DUMMY_HASH = hash_password("not-a-real-password")

@router.post("/login", response_model=schemas.Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    
    user = db.scalar(select(models_enum.User).where(models_enum.User.email == form.username.lower())
    )

    hash_to_check = user.password_hash if user else _DUMMY_HASH
    password_ok = verify_password(form.password, hash_to_check)

    if not user or not password_ok:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password",
            headers={"WWW-Authenticate": "Bearer"}
        )
# The if block is only executed only when the condition is true, in this block the condition is 
# not user or not password_ok. 

# 1. condition user - exists, password_ok = True. so both get flipped. 
# if block --> if False or False --> evaluates to if False --> if block is not executed as expected

# 2. any one of the two is False. not will flip one of them to  True. 
# if block --> if False or True --> evaluates to if True --> if block will be executed as expected

# 3. both are False, both flipped to True
#  if block --> if True or True --> evaluates to if True --> if block will be executed as expected.

# The headers parameter in HTTPException allows you to include additional HTTP response headers in the 
# response sent from the server to the client.

# What does WWW-Authenticate: Bearer mean?

# WWW-Authenticate is a standard HTTP response header, not something specific to FastAPI or Python.
# It informs the client that the server uses the Bearer authentication scheme.
# The client generally sends a token in subsequent requests using the Authorization request header:
# It would work fine without the headers parameter. However, HTTP standards require a WWW-Authenticate 
# challenge in a 401 response. Including it is appropriate for an API that uses Bearer authentication. 
# The headers parameter itself is optional in FastAPI, but including this header makes your 401 response 
# compliant with the HTTP authentication standard.
    
    return schemas.Token(access_token=create_token(user.id))

# OAuth2PasswordRequestForm has fields named username and password. That's the standard, 
# and it's what makes the Authorize button in /docs work. Your email goes in username.

# One identical error for unknown email and wrong password, so attackers can't discover 
# which emails are registered. The dummy hash check is there so the unknown-email path 
# isn't noticeably faster, which would leak the same information through timing.

# Your four old users with the '!' hash simply fail to log in, since verify_password 
# returns False for them.


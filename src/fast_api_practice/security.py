# we will use argon2, it is the modern recommendation

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, InvalidHashError

from datetime import datetime, timezone, timedelta

import jwt
from .config import settings

_ph = PasswordHasher()

def hash_password(password: str) -> str:
    return _ph.hash(password)

def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False    

# The '!' is not a valid Argon2 hash, so _ph.verify raises InvalidHashError rather than 
# VerifyMismatchError. Handle both so a login attempt against those users fails cleanly instead of crashing: 

# The hasher generates a random salt for you and embeds it in the output string, so there's no separate salt column.

"""
The two arguments in verify_password() come from two different sources:
- password: The plain-text password entered by the user during login, extracted from the request body.
- password_hash: The hashed password stored in the database when the user registered.

During login
The user sends their credentials again:
{
    "email": "user@gmail.com",
    "password": "hello123"
}
Your login route retrieves the user from the database using their email.
user = db.scalar(
    select(models.User).where(
        models.User.email == user_credentials.email
    )
)

Now you have both passwords:
utils.verify_password(
    user_credentials.password,
    user.password
)

"""

"""
--------------------------------------  How does Argon2 verify the password? ------------------------------------------

Argon2 does not decrypt the stored password. Instead, it extracts the salt and hashing parameters from the stored hash, 
hashes the password entered during login using those same parameters, and checks whether the result matches.

Function	                        When called	                        Arguments come from
hash_password()	                    Registration	                    Request body
verify_password()	                Login	                            Request body + database
"""

"""
POST /auth/login (email + password) → verify → issue signed token
Later requests: Authorization: Bearer <token> → verify signature + expiry → load user → route runs

python-multipart is needed because the login form is sent as form data. Add to your settings: secret_key, 
algorithm = "HS256", access_token_expire_minutes = 30. Generate the secret with openssl rand -hex 32 and 
keep it in .env (gitignored), never in code. Anyone with this key can forge tokens for any user.
"""

def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)

    payload = {
        "sub": str(user_id), # subject; must be a string
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes)
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


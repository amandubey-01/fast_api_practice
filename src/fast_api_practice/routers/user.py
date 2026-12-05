# register user
# login user -> needs authentication. let's say will add that afterwards
# delete user -> needs to propagate to the tasks and should delete the associated tasks.

from fastapi import APIRouter, status, HTTPException, Depends
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .. import schemas, models_enum
from ..database import get_db
from ..security import hash_password

router = APIRouter(
    prefix="/users",
    tags=["Users"]
)


# @router.post('/', status_code=status.HTTP_201_CREATED, response_model=schemas.UserRead)

# Route path: with prefix="/users", the decorator '/' makes the route /users/. A request to 
# POST /users gets a 307 redirect, which some clients handle badly. Use @router.post("", ...).

@router.post("", status_code=status.HTTP_201_CREATED, response_model=schemas.UserRead)
def create_user(user: schemas.UserCreate, db: Session = Depends(get_db)):

    # hashed_password = hash_password(user.password)

    # user.password = hashed_password

    # new_user = models_enum.User(**user.model_dump())

    """
    Bug: User(**user.model_dump()) will raise a TypeError

    user.password = hashed_password
    new_user = models_enum.User(**user.model_dump())

    model_dump() produces {"name", "email", "password"}, but your User model has no password column. 
    It has password_hash. SQLAlchemy rejects the unknown keyword ('password' is an invalid keyword 
    argument for User). Overwriting user.password with the hash doesn't fix that, because the key is 
    still named password. 
    It's also a 

                      bad habit to mutate the input schema, 

    since the field is now named "password" but holds a hash.
    """

    # Build the model explicitly instead:
    
    new_user = models_enum.User(
        name=user.name,
        email=user.email.lower(), # .lower() so A@x.com and a@x.com can't become two accounts.
        password_hash= hash_password(user.password)
    )


    try:
        db.add(new_user)
        db.commit()
        # db.refresh(new_user)

        # In SQLAlchemy, db.refresh(instance) (or session.refresh(instance)) expires an ORM object's in-memory 
        # attributes and immediately executes a SELECT query to reload its latest state from the database. Any 
        # unflushed local changes on that object are discarded during this process.

    # except IntegrityError as e:
    #     db.rollback()
    #     if getattr(e.orig, "pgcode", None) == "2305": # Unique violation
    #         raise HTTPException(status_code=status.HTTP_409_CONFLICT,
    #                             detail="Email already exists")
    #     raise
    except IntegrityError as e:

        db.rollback()

        if(getattr(e.orig, "sqlstate", None) == "23505"):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Email already exists"
            )
        raise

    # getattr() — Python built-in function.
    # IntegrityError — SQLAlchemy exception class.
    # orig — SQLAlchemy exception attribute.
    # sqlstate — psycopg 3 exception attribute.
    # 23505 — PostgreSQL error code.

    """
    ----------------------- getattr() ------------------------------------------------------------------------

    getattr() is a Python built-in function. It is not a part of SQLAlchemy, FastAPI, or any external library.
    It is used to retrieve the value of an attribute of an object dynamically.

    Syntax: getattr(object, attribute_name, default_value)
    object: The object whose attribute you want to access.
    attribute_name: The name of the attribute as a string.
    default_value: The value returned if the attribute does not exist (optional).

    Example
        class User:
            name = "John"
            age = 25

        user = User()

        print(getattr(user, "name"))           # John
        print(getattr(user, "age"))            # 25
        print(getattr(user, "email", None))    # None

        getattr(user, "name")  is equivalent to: user.name
        
        However, if the attribute doesn't exist:
        user.email                       # Raises AttributeError
        getattr(user, "email", None)       # Returns None

        Here, in this code. getattr(e.orig, "pgcode", None)

        Parameter	            Meaning

        e	                    SQLAlchemy's IntegrityError object
        e.orig	                Original database driver exception
        "pgcode"	            Attribute containing the PostgreSQL error code in psycopg2
        None	                Return value if the attribute doesn't exist

        The purpose of using getattr() here is to avoid raising another exception while handling an existing exception.
    """

    db.refresh(new_user)
    # moved db.refresh out of the try, since it isn't part of the insert that can fail on uniqueness.
    return new_user


"""
    ----------------------------  user: schemas.UserCreate ----------------------------------------------------------------
    This tells FastAPI:
    - Expect incoming request data in the request body.
    - Validate that data against the Pydantic model UserCreate.
    - If validation succeeds, pass the validated data as the user argument.
    - If validation fails, automatically return a 422 Unprocessable Entity response.

    For example: 
    class UserCreate(BaseModel):
        email: EmailStr
        password: str

    client sends
    {
        "email": "aman@example.com",
        "password": "123456"
    }

    FastAPI validates the incoming JSON and constructs a UserCreate object.

    Inside your function, user is no longer just a raw JSON dictionary. It is a Pydantic model instance.

    You can access:
    user.email
    user.password

"""

"""
    ---------------------------------  db: Session = Depends(get_db) --------------------------------------------------
    
    - db: Session specifies that db should be a SQLAlchemy Session object.
    - Depends(get_db) tells FastAPI to execute the dependency function get_db and inject its returned value into db.

    Here's what happens:
    1. A request arrives.
    2. FastAPI executes get_db().
    3. A new database session is created.
    4. FastAPI injects that session into the db parameter.
    5. Your endpoint uses db to interact with the database.
    6. When the request finishes, the dependency cleanup closes the session.
    
"""

"""
    -------------------------------------  response_model=schemas.UserRead --------------------------------------------

    This works in the opposite direction. It tells FastAPI what structure the outgoing response should have.
    class UserRead(BaseModel):
        id: int
        email: EmailStr

        model_config = ConfigDict(from_attributes=True)

    Suppose your endpoint creates a user and returns a SQLAlchemy object: return new_user
    FastAPI uses UserRead to validate and serialize the returned object.
    It also ensures that fields such as the password aren't exposed in the response if they aren't included in UserRead.
    """

"""
    ------------------------------------  Depends() ----------------------------------------------------------------

    In FastAPI, Depends() can be used without explicitly passing a dependency function.
    @router.get("/profile")
    def get_profile(
        current_user: User = Depends()
    ):
    ...

    However, there's an important distinction.

    1. Depends(get_db)
    Here, you explicitly provide a dependency function.   db: Session = Depends(get_db)
    FastAPI executes get_db() and injects its returned value.

    2. Depends() without a parameter
    This is useful when FastAPI can infer the dependency from the type annotation.

    A common example is using a class as a dependency:

    class CommonQueryParams:
    def __init__(
        self,
        skip: int = 0,
        limit: int = 10
    ):
        self.skip = skip
        self.limit = limit
    
    two opitons
    @router.get("/")
    def get_items(
        commons: CommonQueryParams = Depends(CommonQueryParams)
    ):
        return commons

                    or 

    @router.get("/")
    def get_items(
        commons: CommonQueryParams = Depends()
    ):
        return commons

    FastAPI infers CommonQueryParams from the type annotation and instantiates it as a dependency.

    3. What about Depends() in authentication?
    You might also encounter:
    
    def get_current_user(
        token: str = Depends(oauth2_scheme)
    ):
    ...
    Here, Depends does have a parameter: oauth2_scheme.

    And sometimes you'll see:
    @router.get("/users/me", dependencies=[Depends(verify_token)])

    def login(
        user_cred: OAuth2PasswordRequestForm = Depends(),
        db: Session = Depends(get_db)
    ):
    user_cred: OAuth2PasswordRequestForm = Depends()
    Here, FastAPI infers the dependency from the type annotation:
    Internally, FastAPI creates an instance of OAuth2PasswordRequestForm and extracts the required 
    form fields from the incoming request.



    One important distinction

    Code	                                        What FastAPI does
    
    Depends()	                                    Infers dependency from type annotation
    
    Depends(get_db)	                                Calls the specified function
    
    Depends(MyClass)	                            Uses the class as a dependency
    
    dependencies=[Depends(func)]	                Executes dependency without injecting its return value

"""


"""
Things to keep in mind

Never log request bodies that contain passwords.

Normalize emails (lowercase) before storing, otherwise A@x.com and a@x.com become two accounts.

Login later will fetch the user by email, call verify_password, and return a token. Keep the error 
message identical for "no such email" and "wrong password" so attackers can't discover which emails are registered.

Use HTTPS in any real deployment, since the password travels in the request body.
"""

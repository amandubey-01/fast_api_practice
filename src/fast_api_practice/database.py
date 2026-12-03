from sqlalchemy import create_engine, URL
from sqlalchemy.orm import sessionmaker, DeclarativeBase
from .config import settings

SQL_ALCHEMY_DATABASE_URL = URL.create(
    drivername=settings.driver_name,
    username=settings.user_name,
    password=settings.database_password,
    host=settings.host,
    port=settings.port,
    database=settings.database    
)

engine = create_engine(SQL_ALCHEMY_DATABASE_URL) # responsible for establishing the connection

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine) # Factory to create database sessions

class Base(DeclarativeBase): # Parent class for all your database models
    pass

def get_db(): #Provides a session to routes + auto-closes it
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

"""
So when a request comes in:
FastAPI calls get_db()
get_db() creates a session and yields it
That session is passed into your function as db
After the request finishes, the session is automatically closed

**Lifecycle of the session**:
A request comes to your FastAPI server
FastAPI calls get_db()
A new session is created (db = SessionLocal())
Your route function uses that session
After the request is finished (success or error), the finally block runs → db.close()
The session is destroyed

"""
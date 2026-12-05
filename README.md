# Task and Time Tracking API

A FastAPI backend for managing personal tasks and recording time spent on them. Users register with an email and password, sign in to get a JWT, and manage their own tasks and work sessions.

## Features

- Email registration and JWT bearer authentication with Argon2 password hashing.
- Owner-scoped task creation, listing, retrieval, estimate updates, and deletion.
- Work sessions that can be started and paused, with one running session per task.
- Task completion and reopening, with live and historical work included in the total.
- PostgreSQL schema management through Alembic.

## Architecture and stack

The application uses Python 3.13+, FastAPI, Pydantic, SQLAlchemy, PostgreSQL, psycopg, Alembic, Argon2, and PyJWT. Dependencies are managed with uv.

| Location | Responsibility |
| --- | --- |
| `src/fast_api_practice/main.py` | ASGI application, routers, and HTTP error handling |
| `routers/` | HTTP request and response handling |
| `services/task_service.py` | Task ownership, state transitions, and work totals |
| `models.py`, `schemas.py` | SQLAlchemy mappings and Pydantic API schemas |
| `config.py`, `database.py` | Environment settings and request-scoped database sessions |
| `dependencies.py`, `security.py` | Authentication dependencies, password hashing, and JWTs |
| `alembic/` | Versioned schema migrations |

## Local setup

Install Python 3.13+, uv, and PostgreSQL. Create a database and a role with permission to apply the migrations. Run these commands from the repository root:

```bash
uv sync --locked
cp -n .env.example .env
openssl rand -hex 32
```

Set the database connection values in `.env` and use the generated value for `SECRET_KEY`. Then migrate the database and start the API:

```bash
uv run python -m alembic upgrade head
uv run python -m uvicorn fast_api_practice.main:app --reload
```

Swagger UI is available at `http://127.0.0.1:8000/docs`, ReDoc at `/redoc`, and the OpenAPI document at `/openapi.json`. The root route is a lightweight application check.

### Environment variables

Shell environment values override values in the local `.env`.

| Variable | Purpose | Example |
| --- | --- | --- |
| `DRIVER_NAME` | SQLAlchemy database driver | `postgresql+psycopg` |
| `USER_NAME` | PostgreSQL role | `task_tracker` |
| `DATABASE_PASSWORD` | PostgreSQL role password | Set locally |
| `HOST` | Database hostname | `localhost` |
| `PORT` | Database port | `5432` |
| `DATABASE` | Database name | `task_tracker` |
| `SECRET_KEY` | JWT signing key | Random value from `openssl rand -hex 32` |
| `ALGORITHM` | JWT signing algorithm | `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Positive token lifetime in minutes | `30` |

## API

Send JSON for registration, task creation, and estimate updates. Login uses form encoding with the email in the `username` field. All task routes require `Authorization: Bearer <access_token>`.

| Method | Path | Success | Request or behavior |
| --- | --- | --- | --- |
| GET | `/` | 200 | Application check |
| POST | `/users` | 201 | Register with `name`, `email`, and `password` |
| POST | `/auth/login` | 200 | Exchange form fields `username` and `password` for a token |
| POST | `/tasks` | 201 | Create a task with `title` and `estimated_minutes` |
| GET | `/tasks` | 200 | List own tasks, newest first. Supports the `status` query parameter |
| GET | `/tasks/{task_id}` | 200 | Retrieve a task with its work totals |
| PATCH | `/tasks/{task_id}` | 200 | Update `estimated_minutes` on an unfinished task |
| DELETE | `/tasks/{task_id}` | 204 | Delete a task and its time logs |
| POST | `/tasks/{task_id}/start` | 200 | Start a work session and set status to `in_progress` |
| POST | `/tasks/{task_id}/pause` | 200 | Close the running session and keep the current status |
| POST | `/tasks/{task_id}/complete` | 200 | Set status to `completed` and close any running session |
| POST | `/tasks/{task_id}/reopen` | 200 | Set a completed task to `in_progress` and clear its completion time |

New tasks start as `incomplete`. Task responses include `id`, `title`, `estimated_minutes`, `status`, `created_at`, `completed_at`, `total_minutes_worked`, and `is_running`. Work totals include elapsed time from an open session and are rounded to two decimal places.

The API returns `401` for authentication failures, `404` for missing tasks or tasks owned by another user, `409` for duplicate emails or conflicts with the task's current state, and `422` for request validation errors.

```bash
BASE_URL=http://127.0.0.1:8000

curl -X POST "$BASE_URL/users" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Example User","email":"user@example.com","password":"example-password"}'

curl -X POST "$BASE_URL/auth/login" \
  --data-urlencode 'username=user@example.com' \
  --data-urlencode 'password=example-password'

# Set TOKEN to the access_token from the login response.
curl -X POST "$BASE_URL/tasks" \
  -H "Authorization: Bearer $TOKEN" \
  -H 'Content-Type: application/json' \
  -d '{"title":"Prepare a release","estimated_minutes":45}'
```

Accounts created before password authentication was introduced have an unusable password hash. The API currently has no password reset endpoint.

## Tests

Point the environment variables above at a disposable PostgreSQL database with a name ending in `_test`. Apply migrations before running the suite. The tests create users and tasks in that database.

```bash
uv run python -m alembic upgrade head
RUN_POSTGRES_TESTS=1 uv run python -m unittest discover -s tests -v
```

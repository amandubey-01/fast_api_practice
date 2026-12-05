# Database Concepts — SQLAlchemy Transactions

## 1. Session operations

| Method | Purpose |
|---|---|
| `db.add(obj)` | Registers a new object with the session for insertion. |
| `db.flush()` | Sends pending SQL changes to the database within the current transaction. |
| `db.refresh(obj)` | Reloads object attributes from the database. |
| `db.commit()` | Flushes pending changes and commits the transaction. |
| `db.rollback()` | Aborts the current uncommitted transaction. |

## 2. Flush vs commit

| Property | Flush | Commit |
|---|---|---|
| Executes pending INSERT/UPDATE/DELETE | Yes | Yes, through flush |
| Can obtain generated primary key | Yes | Yes |
| Makes changes durable on successful completion | No | Yes |
| Changes can still be rolled back | Yes | No, once committed |
| Ends the transaction | No | Yes |

`flush()` does not merely store changes in Python memory. It actually sends SQL to the database, but the changes remain uncommitted. Other PostgreSQL transactions generally cannot see these uncommitted changes.

`refresh()` can retrieve server-generated values such as timestamps. Some values may already be populated by SQLAlchemy during flush, so refresh is not always necessary.

## 3. Transaction management in a FastAPI POST route

The following pattern validates the response before committing:

```python
@router.post("", status_code=status.HTTP_201_CREATED,
             response_model=schemas.TaskRead)
def create_task(
    task: schemas.TaskCreate,
    db: Session = Depends(get_db),
    current_user: models_enum.User = Depends(dependencies.get_current_user),
):
    new_task = models_enum.Task(
        title=task.title,
        estimated_minutes=task.estimated_minutes,
        user_id=current_user.id,
    )

    try:
        db.add(new_task)
        db.flush()
        db.refresh(new_task)

        response = schemas.TaskRead(
            id=new_task.id,
            title=new_task.title,
            estimated_minutes=new_task.estimated_minutes,
            status=new_task.status,
            created_at=new_task.created_at,
            completed_at=new_task.completed_at,
            total_minutes_worked=0,
            is_running=False,
        )

        db.commit()
        return response

    except Exception:
        db.rollback()
        raise
```

Assumes the route's existing imports and ORM attributes are available. The derived fields are zero and false because a newly created task has no work sessions.

### Execution flow

```text
add -> flush -> refresh -> validate response
                              |
                   +----------+----------+
                   |                     |
                Success               Failure
                   |                     |
                 commit               rollback
                   |                     |
              return response       propagate error
```

The bare `raise` re-raises the original exception after rollback. If a flush fails, an explicit rollback is needed before reusing the session.

## 4. Atomicity and HTTP responses

Atomicity means that database operations within a transaction succeed together or are rolled back together. It does not make database commits and HTTP response delivery one atomic operation.

Validating a Pydantic object before committing prevents the particular validation failure discussed in `fastapi_errors.md` from leaving a committed task. However, subsequent response serialization, middleware, or network failures can still occur after commit.

## 5. Idempotency

A POST request is not inherently idempotent. Repeating it may create multiple records. An API can support idempotency keys by associating a client-provided key with the original operation and result, enforcing uniqueness and handling concurrent retries safely.

**Key takeaway:** Validate before committing where practical, roll back failed transactions, and design retry-safe endpoints when duplicate operations matter.

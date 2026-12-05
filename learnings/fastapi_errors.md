# FastAPI Errors — Pydantic Response Validation

## Error: 500 Internal Server Error

```text
ValidationError: 1 validation error for TaskRead
completed_at
  Field required [type=missing]
```

### Cause

The `TaskRead` schema declares `completed_at: datetime | None`, but the route does not supply this field when constructing `schemas.TaskRead(...)`.

In Pydantic v2, nullable does not mean omittable.

| Declaration | Required | Accepts None |
|---|---|---|
| `completed_at: datetime` | Yes | No |
| `completed_at: datetime \| None` | Yes | Yes |
| `completed_at: datetime \| None = None` | No | Yes |

### Fix 1 — Explicitly pass the field (preferred here)

```python
return schemas.TaskRead(
    id=new_task.id,
    title=new_task.title,
    estimated_minutes=new_task.estimated_minutes,
    status=new_task.status,
    created_at=new_task.created_at,
    completed_at=new_task.completed_at,
    total_minutes_worked=0,
    is_running=False,
)
```

This assumes the ORM model has a `completed_at` attribute. It preserves the actual database value.

### Fix 2 — Define a default

```python
completed_at: datetime | None = None
```

Pydantic uses `None` when the field is omitted. This is appropriate when omission should genuinely mean `None`.

## Why the database insert succeeded despite the 500 error

The original route executed `db.commit()` before constructing `TaskRead`. The validation error therefore occurred after the transaction was committed. The client received an error even though the task was saved.

Verify with:

```sql
SELECT * FROM tasks;
```

Retrying the POST may create duplicates. A rollback cannot undo an already committed transaction.

## Prevention

Use `db.flush()` to obtain database-generated values, construct and validate the response, and then commit. Roll back if an exception occurs before commit. See `database_concepts.md` for the complete pattern.

Even this cannot guarantee successful HTTP delivery after commit; later serialization or network failures remain possible. Idempotency keys can make retries safer.

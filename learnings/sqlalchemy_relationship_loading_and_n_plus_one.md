# SQLAlchemy ORM: Relationship Loading and the N+1 Query Problem

## 1. Context: Task management API

A task can have many time logs (a one-to-many relationship). Each time log has a `task_id` foreign key referencing `tasks.id`. The ORM relationship `Task.time_logs` provides access to the associated log objects.

The API calculates two derived response fields, `total_minutes_worked` and `is_running`, from the logs rather than storing them as columns in the tasks table.

```python
from datetime import datetime, timezone

def to_task_read(task: models_enum.Task) -> schemas.TaskRead:
    now = datetime.now(timezone.utc)
    total_seconds = 0.0
    is_running = False

    for log in task.time_logs:
        if log.ended_at is None:
            is_running = True
            end = now
        else:
            end = log.ended_at
        total_seconds += (end - log.started_at).total_seconds()

    return schemas.TaskRead(
        id=task.id,
        title=task.title,
        estimated_minutes=task.estimated_minutes,
        status=task.status,
        created_at=task.created_at,
        completed_at=task.completed_at,
        total_minutes_worked=round(total_seconds / 60, 2),
        is_running=is_running,
    )
```

An open session contributes time up to the current UTC time. A task without logs returns `0.0` minutes and `False`. This assumes compatible timezone-aware timestamps.

## 2. Lazy loading and the N+1 query problem

```python
@router.get("/", response_model=list[schemas.TaskRead])
def get_tasks(db: Session = Depends(get_db)):
    tasks = db.scalars(select(models_enum.Task)).all()
    return [to_task_read(task) for task in tasks]
```

With the default lazy-loading strategy and unloaded relationships, accessing `task.time_logs` triggers a database query for that task.

For example:

| Task ID | Title |
| --- | --- |
| 1 | FastAPI |
| 2 | PostgreSQL |
| 3 | Docker |

| Log ID | Task ID | Minutes (illustrative) |
| --- | --- | --- |
| 101 | 1 | 30 |
| 102 | 1 | 20 |
| 103 | 2 | 40 |

The SQL executed is conceptually:

```sql
-- Query 1: retrieve all tasks
SELECT * FROM tasks;

-- Queries 2–4: retrieve logs for each task separately
SELECT * FROM time_logs WHERE task_id = 1;
SELECT * FROM time_logs WHERE task_id = 2;
SELECT * FROM time_logs WHERE task_id = 3;
```

The last query returns no rows, but still counts as a database query.

**N + 1 = one initial query to retrieve all tasks + N queries to retrieve their respective logs.** The +1 is the first query, not a final termination check.

| Tasks | Python helper calls | Database queries |
| ---: | ---: | ---: |
| 3 | 3 | 4 |
| 10 | 10 | 11 |
| 100 | 100 | 101 |

The problem is repeated database round trips, not the number of Python function calls.

## 3. Solving N+1 with selectinload()

```python
from sqlalchemy.orm import selectinload

query = select(models_enum.Task).options(
    selectinload(models_enum.Task.time_logs)
)
tasks = db.scalars(query).all()
return [to_task_read(task) for task in tasks]
```

SQLAlchemy retrieves the tasks first and then retrieves their associated logs in a batched query:

```sql
SELECT * FROM tasks;
SELECT * FROM time_logs WHERE task_id IN (1, 2, 3);
```

The ORM uses the foreign key to populate each task's relationship in memory:

```text
Task 1 -> time_logs = [Log 101, Log 102]
Task 2 -> time_logs = [Log 103]
Task 3 -> time_logs = []
```

Accessing `task.time_logs` no longer requires another query because the relationship is already loaded. This is **eager loading**.

For 100 tasks, this typically reduces 101 queries to 2, while the helper function still runs 100 times. Large result sets may require multiple batches; an empty parent result needs no relationship query.

## 4. What is .options()?

`.options()` is a method of SQLAlchemy's `Select` object. It attaches options to a statement, commonly instructions for how the ORM loads relationships or columns. It is not a SQL keyword and does not itself execute a query.

```python
query = (
    select(models_enum.Task)
    .where(models_enum.Task.status == "pending")
    .options(selectinload(models_enum.Task.time_logs))
    .limit(10)
)
tasks = db.scalars(query).all()
```

| Method | Responsibility |
| --- | --- |
| `select()` | What to retrieve |
| `.where()` | Which records to retrieve |
| `.options()` | ORM loading instructions |
| `.limit()` | Maximum number of records |
| `db.scalars()` | Execute the statement and return scalar results |
| `.all()` | Consume the results into a sequence |

Common loader options (imported from `sqlalchemy.orm`):

| Option | Purpose |
| --- | --- |
| `selectinload()` | Eagerly load relationships using batched SELECT IN queries |
| `joinedload()` | Eagerly load relationships using a JOIN |
| `lazyload()` | Load relationships on access |
| `raiseload()` | Raise an exception instead of lazy-loading an unloaded relationship |
| `load_only()` | Initially load only selected columns (plus required identity columns) |

Multiple options can be supplied, for example if the model also has an `owner` relationship:

```python
select(models_enum.Task).options(
    selectinload(models_enum.Task.time_logs),
    joinedload(models_enum.Task.owner),
)
```

## 5. Is selectinload() like a JOIN?

Conceptually yes: both retrieve related data. However, the execution strategy differs.

### SQL LEFT JOIN

```sql
SELECT tasks.id AS task_id, tasks.title, time_logs.id AS log_id
FROM tasks
LEFT JOIN time_logs ON tasks.id = time_logs.task_id;
```

| task_id | title | log_id |
| --- | --- | --- |
| 1 | FastAPI | 101 |
| 1 | FastAPI | 102 |
| 2 | PostgreSQL | 103 |
| 3 | Docker | NULL |

The database performs the association and returns combined rows. Parent data repeats when a parent has multiple children. A LEFT JOIN retains tasks without logs.

### selectinload()

For this simple one-to-many relationship, two separate SELECT statements retrieve the data without repeating parent rows. The ORM associates the objects in Python memory. Tasks without logs have an empty relationship collection.

### joinedload()

SQLAlchemy can also use a JOIN to populate the ORM relationship:

```python
from sqlalchemy.orm import joinedload

query = select(models_enum.Task).options(
    joinedload(models_enum.Task.time_logs)
)
tasks = db.scalars(query).unique().all()
```

`joinedload()` uses a LEFT OUTER JOIN by default. For a one-to-many collection, `.unique()` is required to deduplicate parent ORM results. It does not remove the repeated parent data transferred in the SQL result.

An explicit `.join()` is not the same as `joinedload()`: it changes the SQL FROM clause and can be used to filter or order results, but does not by itself populate a relationship collection.

## 6. Comparison

| Feature | Lazy loading | selectinload() | joinedload() |
| --- | --- | --- | --- |
| Loading strategy | Lazy | Eager | Eager |
| Queries for 100 tasks | 101 | Usually 2 | 1 |
| SQL JOIN for this relationship | No | No | Yes |
| Batched SQL IN | No | Yes | No |
| Repeated parent data in SQL results | No | No | Yes |
| Solves N+1 | No | Yes | Yes |

## 7. Recommendation for the task API

Use `selectinload(Task.time_logs)` for the list route when the response helper needs the log objects. It is a good default for this one-to-many relationship and avoids repeated database round trips and duplicated parent data.

If the log history grows very large and the API only needs totals and running status, consider computing these using SQL aggregates instead of loading every log into Python. A LEFT JOIN (or an aggregated subquery) and `COALESCE` can preserve tasks without logs and return zero totals.

**Key takeaway:** `select()` determines what is retrieved; `.options()` configures ORM loading; `selectinload()` batches relationship queries; `joinedload()` loads relationships through a JOIN.

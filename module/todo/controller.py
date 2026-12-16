import uuid

from fastapi import status
from pydantic import TypeAdapter
from sqlalchemy import Numeric, and_, cast, delete, exists, func, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from config.db import Tx, db
from module.todo.dto import (
  PageQuery,
  ReminderFrequency,
  SummaryCounts,
  Todo,
  TodoAnalytics,
  TodoCreate,
  TodoSettings,
  TodoSettingsUpdate,
  TodoStateQuery,
  TodoSummary,
  TodoUpdate,
)
from module.todo.schema import todo_settings, todos
from module.user.dto import User
from module.user.schema import users
from shared.response import (
  APIResponse,
  Error,
  ErrorResponse,
  Result,
  format_error,
)

todo_adapter = TypeAdapter(list[Todo])


async def get_todo(todo_id: uuid.UUID, user: User) -> Result[Todo]:
  one_todo = and_(
    todos.c.id == todo_id, todos.c.completed_at.is_(None), users.c.id == user.id
  )
  try:
    row = await db.query_one(select(todos).where(one_todo))
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  if row is None:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason="[Not found]:Todo not found"
      )
    )

  return APIResponse(
    message="OK",
    data=Todo.model_validate(row),
  )


async def get_todos(
  pagination: PageQuery,
  param: TodoStateQuery,
  user: User,
) -> Result[TodoSummary]:
  active_cond = todos.c.deleted_at.is_(None)
  deleted_cond = todos.c.deleted_at.is_not(None)

  completed_cond = todos.c.completed.is_(True)
  pending_cond = todos.c.completed.is_not(True)

  row_filters = [todos.c.user_id == user.id]
  row_filters.append(deleted_cond if param.deleted else active_cond)

  if param.completed is True:
    row_filters.append(completed_cond)
  elif param.completed is False:
    row_filters.append(pending_cond)

  total_active = func.count(todos.c.id).filter(active_cond)
  completed_active = func.count(todos.c.id).filter(active_cond, completed_cond)
  total_all_time = func.count(todos.c.id)
  total_deleted = func.count(todos.c.id).filter(deleted_cond)

  try:
    rows = await db.query_all(
      select(
        todos.c.id,
        todos.c.todo,
        todos.c.description,
        todos.c.completed,
        todos.c.created_at,
        todos.c.updated_at,
      )
      .where(and_(*row_filters))
      .order_by(todos.c.completed.desc())
      .limit(pagination.limit)
      .offset(pagination.offset)
    )

    analytics = await db.query_one(
      select(
        # 1. Core Counts
        total_all_time.label("all_time_created"),
        total_active.label("active_total"),
        completed_active.label("active_completed"),
        func.count(todos.c.id)
        .filter(active_cond, pending_cond)
        .label("active_pending"),
        total_deleted.label("deleted_total"),
        # 2. Behavioral Breakdown of Deleted Items
        func.count(todos.c.id)
        .filter(deleted_cond, completed_cond)
        .label("deleted_after_completion"),
        func.count(todos.c.id)
        .filter(deleted_cond, pending_cond)
        .label("abandoned_incomplete"),
        # 3. Percentages (cast to Numeric so PostgreSQL ROUND(numeric, 1) succeeds)
        func.round(
          cast(completed_active, Numeric) * 100 / func.nullif(total_active, 0),
          1,
        ).label("completion_rate_pct"),
        func.round(
          cast(total_deleted, Numeric) * 100 / func.nullif(total_all_time, 0),
          1,
        ).label("deletion_rate_pct"),
        func.count(todos.c.id)
        .filter(todos.c.completed.is_(None))
        .label("null_completed_flag_count"),
      ).where(todos.c.user_id == user.id)
    )

    analytics_validated = TodoAnalytics.model_validate(analytics, from_attributes=True)
    todos_validated = todo_adapter.validate_python(rows)

    data = TodoSummary(
      summary=SummaryCounts(
        completed=analytics.active_completed,
        pending=analytics.active_pending,
      ),
      analytics=analytics_validated,
      todo_list=todos_validated,
    )

    if analytics.active_total == 0 and len(rows) == 0:
      return APIResponse(message="OK", data=[])

  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(message="OK", data=data)


async def create_todo(input: TodoCreate, user: User) -> Result[Todo]:
  async def run(tx: Tx) -> Result[Todo]:
    row = await tx.query_one(
      (
        pg_insert(todos)
        .values(todo=input.todo, description=input.description, user_id=user.id)
        .on_conflict_do_nothing(
          index_elements=["todo", "user_id"], index_where=todos.c.deleted_at.is_(None)
        )
        .returning(todos)
      )
    )

    if row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_409_CONFLICT,
          field="todo",
          reason=f"[Conflict]: Todo '{input.todo}' already exists",
        )
      )

    settings_row = await tx.query_one(
      pg_insert(todo_settings)
      .values(todo_id=row.id, reminder=False, reminder_frequency=ReminderFrequency.NONE)
      .returning(todo_settings.c.id)
    )

    if settings_row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          field="todo",
          reason="Failed to create todo_settings row",
        )
      )

    return APIResponse(
      message="Created",
      data=Todo.model_validate(dict(row)),
    )

  try:
    return await db.transaction(run)
  except Exception as e:
    print(e)
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )


async def update_todo(
  todo_id: uuid.UUID,
  input: TodoUpdate,
  user: User,
) -> Result[Todo]:
  active_todo_cond = and_(
    todos.c.id == todo_id,
    todos.c.user_id == user.id,
    todos.c.deleted_at.is_(None),
  )
  updates = input.model_dump(
    exclude_unset=True,
    exclude_none=True,
  )
  if not updates:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_400_BAD_REQUEST,
        field="update fields empty",
        reason="[Validation]: No fields to update",
      )
    )

  try:
    row = await db.query_one(
      update(todos)
      .where(
        and_(
          active_todo_cond,
          todos.c.completed.is_(False),
        )
      )
      .values(**updates)
      .returning(todos)
    )

    if row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND, reason="[Failed]: Todo update failed"
        )
      )
    todo_validated = Todo.model_validate(row)
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(
    message="Updated",
    data=todo_validated,
  )


async def delete_todo(todo_id: uuid.UUID, user: User) -> Result[dict[str, uuid.UUID]]:
  active_todo_cond = and_(
    todos.c.id == todo_id,
    todos.c.user_id == user.id,
    todos.c.deleted_at.is_(None),
  )
  try:
    deleted = await db.query_one(
      delete(todos).where(active_todo_cond).returning(todos.c.id)
    )

    if deleted is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND, reason="[Failed]: Failed to delete"
        )
      )

  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(
    message="Todo deleted",
    data={"id": deleted.id},
  )


async def update_todo_settings(
  todo_id: uuid.UUID, input: TodoSettingsUpdate, user: User
) -> Result[TodoSettings]:
  updates = input.model_dump(
    exclude_unset=True,
    exclude_none=True,
  )
  if not updates:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_400_BAD_REQUEST,
        field="update fields empty",
        reason="[Validation]: No fields to update",
      )
    )

  try:
    row = await db.query_one(
      update(todo_settings)
      .where(
        and_(
          todo_settings.c.todo_id == todo_id,
          exists(
            select(todos.c.id).where(
              and_(
                todos.c.id == todo_id,
                todos.c.user_id == user.id,
                todos.c.deleted_at.is_(None),
                todos.c.completed.is_(False),
              )
            )
          ),
        )
      )
      .values(**updates)
      .returning(todo_settings)
    )

    if row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND, reason="[Failed]: Todo update failed"
        )
      )
    settings_validated = TodoSettings.model_validate(row)
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(
    message="Updated",
    data=settings_validated,
  )

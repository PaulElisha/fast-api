import uuid

from fastapi import status
from pydantic import TypeAdapter
from sqlalchemy import (
  Numeric,
  and_,
  cast,
  delete,
  exists,
  func,
  select,
  update,
)
from sqlalchemy.dialects.postgresql import insert as pg_insert

from config.db import Tx, db
from module.todo.dto import (
  PageQuery,
  ReminderFrequency,
  Todo,
  TodoAnalytics,
  TodoCreate,
  TodoListResponse,
  TodoProgress,
  TodoSettings,
  TodoSettingsUpdate,
  TodoStateQuery,
  TodoStatus,
  TodoUpdate,
)
from module.todo.schema import (
  todo_progress,
  todo_settings,
  todos,
)
from module.todo.util import (
  active_condition,
  build_effective_status_expr,
  build_pending_pct_expr,
  deleted_condition,
  get_todo_join,
  resolve_label_color,
)
from module.user.dto import User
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
    todos.c.id == todo_id,
    todos.c.user_id == user.id,
  )
  try:
    row = await db.query_one(select(todos).where(one_todo))

    if row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          reason="[Not found]:Todo not found",
        )
      )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  return APIResponse(
    message="OK",
    data=Todo.model_validate(row),
  )


async def get_todos(
  pagination: PageQuery,
  param: TodoStateQuery,
  user: User,
) -> Result[TodoListResponse]:
  active_cond = active_condition()
  deleted_cond = deleted_condition()
  status_expr = build_effective_status_expr()
  pending_expr = build_pending_pct_expr()
  from_clause = get_todo_join()

  row_filters = [
    todos.c.user_id == user.id,
    deleted_cond if param.deleted else active_cond,
  ]

  if param.todo_status is not None:
    status_value = (
      param.todo_status.value
      if hasattr(param.todo_status, "value")
      else str(param.todo_status)
    )
    row_filters.append(status_expr == status_value)

  try:
    rows = await db.query_all(
      select(
        todos.c.id,
        todos.c.todo,
        todos.c.description,
        todos.c.todo_status,
        status_expr,
        todos.c.deleted_at.is_not(None).label("is_deleted"),
        todos.c.start_date,
        todos.c.end_date,
        todos.c.created_at,
        todos.c.updated_at,
        todo_progress.c.start_range,
        todo_progress.c.end_range,
        todo_progress.c.progress_count,
        todo_progress.c.progress_label,
        pending_expr,
      )
      .select_from(from_clause)
      .where(and_(*row_filters))
      .order_by(status_expr.desc(), todos.c.created_at.desc())
      .limit(pagination.limit)
      .offset(pagination.offset)
    )

    items = todo_adapter.validate_python(rows)
    data = TodoListResponse(
      items=items,
      limit=pagination.limit,
      offset=pagination.offset,
      count=len(items),
    )

  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(message="OK", data=data)


async def get_todo_analytics(user: User) -> Result[TodoAnalytics]:
  active_cond = active_condition()
  deleted_cond = deleted_condition()
  status_expr = build_effective_status_expr()
  from_clause = get_todo_join()
  completed_cond = status_expr == TodoStatus.COMPLETED.value
  pending_cond = status_expr.in_(
    [
      TodoStatus.PENDING.value,
      "not_started",
      TodoStatus.STARTED.value,
      "overdue",
    ]
  )

  total_all_time = func.count(todos.c.id)
  total_active = func.count(todos.c.id).filter(active_cond)
  total_deleted = func.count(todos.c.id).filter(deleted_cond)
  completed_active = func.count(todos.c.id).filter(active_cond, completed_cond)
  pending_active = func.count(todos.c.id).filter(active_cond, pending_cond)
  deleted_after_completion = func.count(todos.c.id).filter(deleted_cond, completed_cond)
  abandoned_incomplete = func.count(todos.c.id).filter(deleted_cond, ~completed_cond)

  try:
    row = await db.query_one(
      select(
        total_all_time.label("all_time_created"),
        total_active.label("active_total"),
        pending_active.label("pending_active"),
        total_deleted.label("deleted_total"),
        deleted_after_completion.label("deleted_after_completion"),
        abandoned_incomplete.label("abandoned_incomplete"),
        func.round(
          cast(completed_active, Numeric) * 100 / func.nullif(total_active, 0),
          1,
        ).label("completion_rate_pct"),
        func.round(
          cast(total_deleted, Numeric) * 100 / func.nullif(total_all_time, 0),
          1,
        ).label("deletion_rate_pct"),
        func.count(todos.c.id).filter(active_cond).label("null_deleted_flag_count"),
        func.count(todos.c.id)
        .filter(todos.c.todo_status.is_(None))
        .label("null_completed_flag_count"),
      )
      .select_from(from_clause)
      .where(todos.c.user_id == user.id)
    )

    analytics = TodoAnalytics.model_validate(row, from_attributes=True)

  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(message="OK", data=analytics)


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

    progress_row = await tx.query_one(
      pg_insert(todo_progress).values(todo_id=row.id).returning(todo_progress.c.id)
    )

    if progress_row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          field="todo",
          reason="Failed to create todo_settings row",
        )
      )

    # reminder_rule = or_(
    #   todo_settings.c.reminder.is_(True),
    #   and_(
    #     todo_settings.c.reminder_frequency == "none",
    #     todo_settings.c.remind_at.is_(None),
    #   ),
    # )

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


async def mark_todo_start(
  todo_id: uuid.UUID,
  user: User,
) -> Result[TodoProgress]:
  async def run(tx: Tx) -> Result[TodoProgress]:
    existing = await tx.query_one(
      select(
        todos.c.id,
        todos.c.todo,
        todos.c.description,
        todos.c.todo_status,
        todo_progress.c.id.label("progress_id"),
        todo_progress.c.progress_count,
        todo_progress.c.start_range,
        todo_progress.c.end_range,
      )
      .select_from(todos.join(todo_progress, todo_progress.c.todo_id == todos.c.id))
      .where(
        todos.c.id == todo_id,
        todos.c.user_id == user.id,
        todos.c.deleted_at.is_(None),
      )
    )

    if existing is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND,
          field="todo_id",
          reason="Todo not found",
        )
      )

    start_val = existing.start_range
    end_val = existing.end_range
    current_progress = existing.progress_count

    target_progress = min(max(current_progress, start_val), end_val)
    label = resolve_label_color(
      target_progress=target_progress,
      start_val=start_val,
      end_val=end_val,
      is_completed=(existing.todo_status == TodoStatus.COMPLETED.value),
      is_overdue=False,
      is_failed=(existing.todo_status == TodoStatus.FAILED.value),
    )

    updated_progress = await tx.query_one(
      update(todo_progress)
      .where(todo_progress.c.todo_id == todo_id)
      .values(progress_count=target_progress, progress_label=label.value)
      .returning(todo_progress)
    )

    if updated_progress is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_500_INTERNAL_SERVER_ERROR,
          field="todo_id",
          reason="Failed to update todo progress",
        )
      )

    if existing.todo_status == TodoStatus.PENDING.value:
      await tx.execute(
        update(todos)
        .where(
          todos.c.id == todo_id,
          todos.c.user_id == user.id,
        )
        .values(todo_status=TodoStatus.STARTED.value)
      )

    return APIResponse(
      message="Started",
      data=TodoProgress.model_validate(dict(updated_progress)),
    )

  try:
    return await db.transaction(run)
  except Exception as e:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_400_BAD_REQUEST,
        reason=format_error(e),
      )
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
          todos.c.todo_status != input.todo_status,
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

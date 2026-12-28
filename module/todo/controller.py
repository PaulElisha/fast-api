import uuid

from fastapi import status
from pydantic import TypeAdapter
from sqlalchemy import (
  Numeric,
  and_,
  case,
  cast,
  exists,
  func,
  or_,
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
  TodoList,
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
  get_progress_subquery,
  get_todo_join,
  resolve_label_color,
  to_utc,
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
  deleted_cond = deleted_condition()
  progress_subq = get_progress_subquery()
  status_expr = build_effective_status_expr(progress_subq).label("effective_status")
  pending_expr = build_pending_pct_expr(progress_subq)
  from_clause = get_todo_join(progress_subq)

  one_todo = and_(
    todos.c.id == todo_id,
    todos.c.user_id == user.id,
    todos.c.deleted_at.is_(None),
  )

  try:
    row = await db.query_one(
      select(
        todos.c.id,
        todos.c.todo,
        todos.c.description,
        todos.c.todo_status,
        status_expr,
        deleted_cond.label("is_deleted"),
        todos.c.start_date,
        todos.c.end_date,
        todos.c.created_at,
        todos.c.updated_at,
        progress_subq.c.start_range,
        progress_subq.c.end_range,
        progress_subq.c.progress_count,
        progress_subq.c.progress_label,
        pending_expr,
      )
      .select_from(from_clause)
      .where(one_todo)
    )
  except Exception as e:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
    )

  if row is None:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_404_NOT_FOUND,
        reason="[Not found]:Todo not found",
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
) -> Result[TodoList]:
  active_cond = active_condition()
  deleted_cond = deleted_condition()
  progress_subq = get_progress_subquery()
  status_expr = build_effective_status_expr(progress_subq).label("effective_status")

  pending_expr = build_pending_pct_expr(progress_subq)
  total_window_expr = func.count(todos.c.id).over().label("total")
  from_clause = get_todo_join(progress_subq)

  status_priority_expr = case(
    (status_expr == "overdue", 1),
    (status_expr == "failed", 2),
    (status_expr == "active_pending", 3),
    (status_expr == TodoStatus.STARTED.value, 4),
    (status_expr == "not_started", 5),
    (status_expr == TodoStatus.DEFAULT_PENDING.value, 6),
    (status_expr == TodoStatus.COMPLETED.value, 7),
    (status_expr == TodoStatus.CANCELLED.value, 8),
    else_=9,
  )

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
    row_filters.append(todos.c.todo_status == status_value)

  if param.effective_status is not None:
    row_filters.append(status_expr == param.effective_status)

  try:
    rows = await db.query_all(
      select(
        todos.c.id,
        todos.c.todo,
        todos.c.description,
        todos.c.todo_status,
        status_expr,
        deleted_cond.label("is_deleted"),
        todos.c.start_date,
        todos.c.end_date,
        todos.c.created_at,
        todos.c.updated_at,
        progress_subq.c.start_range,
        progress_subq.c.end_range,
        progress_subq.c.progress_count,
        progress_subq.c.progress_label,
        pending_expr,
        total_window_expr,
      )
      .select_from(from_clause)
      .where(and_(*row_filters))
      .order_by(status_priority_expr.asc(), todos.c.created_at.desc())
      .limit(pagination.limit)
      .offset(pagination.offset)
    )

    items = todo_adapter.validate_python(rows)
    total = (
      int(rows[0].total if hasattr(rows[0], "total") else rows[0]["total"])
      if rows
      else 0
    )
    data = TodoList(
      items=items,
      limit=pagination.limit,
      offset=pagination.offset,
      count=len(items),
      total=total,
    )

  except Exception as e:
    import traceback

    traceback.print_exc()
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
    )

  return APIResponse(message="OK", data=data)


async def get_todo_analytics(user: User) -> Result[TodoAnalytics]:
  active_cond = active_condition()
  deleted_cond = deleted_condition()
  progress_subq = get_progress_subquery()
  status_expr = build_effective_status_expr(progress_subq)
  from_clause = get_todo_join(progress_subq)

  completed_cond = status_expr == TodoStatus.COMPLETED.value
  failed_cond = status_expr == "failed"
  pending_cond = status_expr.in_(
    [
      TodoStatus.DEFAULT_PENDING.value,
      "not_started",
      TodoStatus.STARTED.value,
      "active_pending",
      "overdue",
    ]
  )

  total_all_time = func.count(todos.c.id)
  total_active = func.count(todos.c.id).filter(active_cond)
  total_deleted = func.count(todos.c.id).filter(deleted_cond)
  completed_active = func.count(todos.c.id).filter(active_cond, completed_cond)
  pending_active = func.count(todos.c.id).filter(active_cond, pending_cond)
  failed_active = func.count(todos.c.id).filter(active_cond, failed_cond)
  deleted_after_completion = func.count(todos.c.id).filter(deleted_cond, completed_cond)
  abandoned_incomplete = func.count(todos.c.id).filter(deleted_cond, ~completed_cond)

  try:
    row = await db.query_one(
      select(
        total_all_time.label("all_time_created"),
        total_active.label("active_total"),
        pending_active.label("pending_active"),
        failed_active.label("failed_active"),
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
        func.count(todos.c.id)
        .filter(progress_subq.c.todo_id.is_(None))
        .label("null_deleted_flag_count"),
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
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
    )

  return APIResponse(message="OK", data=analytics)


async def create_todo(input: TodoCreate, user: User) -> Result[Todo]:
  async def run(tx: Tx) -> Result[Todo]:
    row = await tx.query_one(
      (
        pg_insert(todos)
        .values(
          todo=input.todo,
          description=input.description,
          user_id=user.id,
          start_date=to_utc(input.start_date),
          end_date=to_utc(input.end_date),
        )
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
    try:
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

    except Exception as e:
      return ErrorResponse(
        detail=Error(code=status.WS_1011_INTERNAL_ERROR, reason=format_error(e))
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

    ## 0 -> +20
    try:
      updated_progress = await tx.query_one(
        update(todo_progress)
        .where(todo_progress.c.todo_id == todo_id)
        .values(progress_count=target_progress, progress_label=label.value)
        .returning(todo_progress)
      )

      if not updated_progress:
        return ErrorResponse(
          detail=Error(
            code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            field="todo_id",
            reason="Failed to update todo progress",
          )
        )

      next_status = (
        TodoStatus.STARTED.value
        if existing.todo_status == TodoStatus.DEFAULT_PENDING.value
        else existing.todo_status
      )

      await tx.execute(
        update(todos)
        .where(
          todos.c.id == todo_id,
          todos.c.user_id == user.id,
          todos.c.todo_status != next_status,
        )
        .values(todo_status=next_status)
      )
    except Exception as e:
      return ErrorResponse(
        detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
      )

    updated_todo_progress = {
      "id": existing.id,
      "todo": existing.todo,
      "description": existing.description,
      "todo_status": next_status,
      "progress_id": updated_progress.id,
      "progress_count": updated_progress.progress_count,
      "start_range": updated_progress.start_range,
      "end_range": updated_progress.end_range,
    }

    return APIResponse(
      message="Started",
      data=TodoProgress.model_validate(updated_todo_progress),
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

  conditions = [
    todos.c.id == todo_id,
    todos.c.user_id == user.id,
    todos.c.deleted_at.is_(None),
    todos.c.todo.is_distinct_from(updates["todo"]),
    todos.c.description.is_distinct_from(updates["description"]),
  ]
  if input.todo_status is not None:
    conditions.append(todos.c.todo_status != input.todo_status)

  try:
    row = await db.query_one(
      update(todos).where(or_(*conditions)).values(**updates).returning(todos)
    )

    if row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND,
          reason="[Failed]: Todo update failed",
        )
      )
    todo_validated = Todo.model_validate(row)
  except Exception as e:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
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
      update(todos)
      .where(active_todo_cond)
      .values(deleted_at=func.now())
      .returning(todos.c.id)
    )

    if deleted is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND,
          reason="[Failed]: Failed to delete",
        )
      )

  except Exception as e:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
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
                todos.c.todo_status != TodoStatus.COMPLETED.value,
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
          code=status.HTTP_404_NOT_FOUND,
          reason="[Failed]: Todo update failed",
        )
      )
    settings_validated = TodoSettings.model_validate(row)
  except Exception as e:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        reason=format_error(e),
      )
    )

  return APIResponse(
    message="Updated",
    data=settings_validated,
  )

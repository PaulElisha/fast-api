from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import (
  ColumnElement,
  Numeric,
  Subquery,
  and_,
  case,
  cast,
  func,
  or_,
  select,
)
from sqlalchemy.sql.selectable import Join

from module.todo.dto import Label, TodoStatus
from module.todo.schema import todo_progress, todos


def get_progress_subquery() -> Subquery:
  return (
    select(
      todo_progress.c.todo_id,
      func.max(todo_progress.c.progress_count).label("progress_count"),
      func.max(todo_progress.c.start_range).label("start_range"),
      func.max(todo_progress.c.end_range).label("end_range"),
      func.max(todo_progress.c.progress_label).label("progress_label"),
    )
    .group_by(todo_progress.c.todo_id)
    .subquery()
  )


def get_todo_join(progress_subq: Subquery) -> Join:
  return todos.outerjoin(progress_subq, todos.c.id == progress_subq.c.todo_id)


def active_condition() -> ColumnElement[bool]:
  return todos.c.deleted_at.is_(None)


def deleted_condition() -> ColumnElement[bool]:
  return todos.c.deleted_at.is_not(None)


def build_effective_status_expr(
  progress_subq: Subquery, include_deleted_labels: bool = False
):
  now_expr = func.now()

  prog = func.coalesce(progress_subq.c.progress_count, 0)
  s_range = func.coalesce(progress_subq.c.start_range, 20)
  e_range = func.coalesce(progress_subq.c.end_range, 100)

  is_completed = todos.c.todo_status == TodoStatus.COMPLETED.value
  is_cancelled = todos.c.todo_status == TodoStatus.CANCELLED.value
  is_default_pending = todos.c.todo_status == TodoStatus.DEFAULT_PENDING.value
  has_started = todos.c.todo_status == TodoStatus.STARTED.value

  start_reached = and_(
    todos.c.start_date.is_not(None),
    todos.c.start_date <= now_expr,
  )

  has_real_deadline = and_(
    todos.c.end_date.is_not(None),
    todos.c.start_date.is_distinct_from(todos.c.end_date),
  )
  is_past_end = and_(has_real_deadline, todos.c.end_date < now_expr)
  before_end = or_(
    todos.c.end_date.is_(None),
    todos.c.start_date == todos.c.end_date,
    now_expr < todos.c.end_date,
  )

  reached_end_range = and_(
    progress_subq.c.end_range.is_not(None),
    prog >= e_range,
  )
  in_progress_range = and_(
    prog > s_range,
    prog < e_range,
  )

  base_expr = case(
    (or_(is_completed, reached_end_range), "completed"),
    (is_cancelled, "cancelled"),
    (and_(is_past_end, is_default_pending, prog <= s_range), "failed"),
    (and_(is_past_end, has_started, prog < e_range), "overdue"),
    (and_(has_started, in_progress_range, before_end), "active_pending"),
    (and_(is_default_pending, start_reached, prog <= s_range), "not_started"),
    (and_(has_started, prog < e_range), "started"),
    else_=todos.c.todo_status,
  )

  if not include_deleted_labels:
    return base_expr

  is_deleted = deleted_condition()
  return case(
    (and_(is_deleted, base_expr == "failed"), "failed_deleted"),
    (and_(is_deleted, base_expr == "overdue"), "overdue_deleted"),
    (and_(is_deleted, base_expr == "active_pending"), "active_pending_deleted"),
    (and_(is_deleted, base_expr == "not_started"), "not_started_deleted"),
    (and_(is_deleted, base_expr == "cancelled"), "cancelled_deleted"),
    else_=base_expr,
  )


def build_pending_pct_expr(progress_subq: Subquery):
  now_ts = func.now()
  is_cancelled = todos.c.todo_status == TodoStatus.CANCELLED.value
  is_completed = or_(
    todos.c.todo_status == TodoStatus.COMPLETED.value,
    progress_subq.c.progress_count == progress_subq.c.end_range,
  )
  before_end_date = or_(
    todos.c.end_date.is_(None),
    now_ts < todos.c.end_date,
  )
  at_or_after_start_date = or_(
    todos.c.start_date.is_(None),
    now_ts >= todos.c.start_date,
  )

  in_progress_window = and_(
    active_condition(),
    ~is_cancelled,
    ~is_completed,
    at_or_after_start_date,
    before_end_date,
    progress_subq.c.progress_count > progress_subq.c.start_range,
    progress_subq.c.progress_count < progress_subq.c.end_range,
  )

  span_expr = func.nullif(
    progress_subq.c.end_range - progress_subq.c.start_range,
    0,
  )

  return case(
    (
      in_progress_window,
      func.round(
        cast(
          (progress_subq.c.end_range - progress_subq.c.progress_count) * 100,
          Numeric,
        )
        / span_expr,
        1,
      ),
    ),
    else_=None,
  ).label("pending_percent")


def resolve_label_color(
  *,
  target_progress: int,
  start_val: int = 20,
  end_val: int = 100,
  is_completed: bool = False,
  is_overdue: bool = False,
  is_failed: bool = False,
) -> Label:
  if is_completed or target_progress >= end_val:
    return Label.GREEN
  if is_failed or is_overdue:
    return Label.RED
  if target_progress <= 0:
    return Label.GREY
  if target_progress < start_val:
    return Label.RED
  if target_progress < 40:
    return Label.BLUE
  return Label.YELLOW


def to_utc(value: datetime | str, tz: str | None = None) -> datetime:
  if isinstance(value, str):
    dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
  else:
    dt = value

  if dt.tzinfo is None:
    if tz is None:
      raise ValueError("naive datetime requires a timezone")
    dt = dt.replace(tzinfo=ZoneInfo(tz))

  return dt.astimezone(timezone.utc)

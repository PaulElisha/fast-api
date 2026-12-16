from sqlalchemy import (
  ColumnElement,
  Numeric,
  and_,
  case,
  cast,
  func,
  literal,
  or_,
)
from sqlalchemy.sql.selectable import Join

from module.todo.dto import Label, TodoStatus
from module.todo.schema import todo_progress, todos


def get_todo_join() -> Join:
  return todos.outerjoin(todo_progress, todos.c.id == todo_progress.c.todo_id)


def active_condition() -> ColumnElement[bool]:
  return todos.c.deleted_at.is_(None)


def deleted_condition() -> ColumnElement[bool]:
  return todos.c.deleted_at.is_not(None)


def build_effective_status_expr():
  now_ts = func.now()
  is_cancelled = todos.c.todo_status == TodoStatus.CANCELLED.value
  is_completed = or_(
    todos.c.todo_status == TodoStatus.COMPLETED.value,
    todo_progress.c.progress_count == todo_progress.c.end_range,
  )
  has_progressed = and_(
    todo_progress.c.progress_count.is_not(None),
    todo_progress.c.progress_count > 0,
    or_(
      todos.c.todo_status == TodoStatus.STARTED.value,
      todo_progress.c.progress_count >= todo_progress.c.start_range,
    ),
  )
  past_end_date = and_(
    todos.c.end_date.is_not(None),
    now_ts >= todos.c.end_date,
  )
  before_end_date = or_(
    todos.c.end_date.is_(None),
    now_ts < todos.c.end_date,
  )
  at_or_after_start_date = or_(
    todos.c.start_date.is_(None),
    now_ts >= todos.c.start_date,
  )

  return case(
    (is_cancelled, literal(TodoStatus.CANCELLED.value)),
    (is_completed, literal(TodoStatus.COMPLETED.value)),
    (
      and_(past_end_date, has_progressed),
      literal("overdue"),
    ),
    (
      and_(past_end_date, ~has_progressed),
      literal(TodoStatus.FAILED.value),
    ),
    (
      and_(
        at_or_after_start_date,
        before_end_date,
        ~has_progressed,
      ),
      literal("not_started"),
    ),
    (
      and_(at_or_after_start_date, has_progressed),
      literal(TodoStatus.STARTED.value),
    ),
    else_=literal(TodoStatus.PENDING.value),
  ).label("effective_status")


def build_pending_pct_expr():
  now_ts = func.now()
  is_cancelled = todos.c.todo_status == TodoStatus.CANCELLED.value
  is_completed = or_(
    todos.c.todo_status == TodoStatus.COMPLETED.value,
    todo_progress.c.progress_count == todo_progress.c.end_range,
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
    todos.c.deleted_at.is_(None),
    ~is_cancelled,
    ~is_completed,
    at_or_after_start_date,
    before_end_date,
    todo_progress.c.progress_count > todo_progress.c.start_range,
    todo_progress.c.progress_count < todo_progress.c.end_range,
  )

  span_expr = func.nullif(todo_progress.c.end_range - todo_progress.c.start_range, 0)

  return case(
    (
      in_progress_window,
      func.round(
        cast(
          (todo_progress.c.end_range - todo_progress.c.progress_count) * 100,
          Numeric,
        )
        / span_expr,
        1,
      ),
    ),
    else_=None,
  ).label("pending_percent")


active_cond = active_condition()
deleted_cond = deleted_condition()
status_expr = build_effective_status_expr()
pending_expr = build_pending_pct_expr()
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
from_clause = get_todo_join()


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

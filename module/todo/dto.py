import uuid
from datetime import datetime
from enum import Enum
from typing import Optional

from pydantic import (
  BaseModel,
  ConfigDict,
  Field,
)


class TodoBase(BaseModel):
  todo: str = Field(description="Short title or summary of the todo item")
  description: str = Field(description="Detailed notes or context for the todo item")


class TodoCreate(TodoBase):
  start_date: datetime
  end_date: datetime


## Progress
## -id
## -todo_id
## -start_range
## -end_range
## -progress_count (incremental by 20)
## -label (red, yellow, blue - by progress_count)


class Label(str, Enum):
  RED = "red"
  BLUE = "blue"
  YELLOW = "yellow"
  GREEN = "green"
  GREY = "grey"


class TodoStatus(str, Enum):
  DEFAULT_PENDING = "default_pending"
  STARTED = "started"
  COMPLETED = "completed"
  FAILED = "failed"
  CANCELLED = "cancelled"

  ## default status
  ## default_pending - (when created -> time has not reach)
  ## started - (now == start_time, set to started -> progress_count auto_trigger from 0 - +20)
  ## active_pending_not_overdue/pending - (set to started, progress_count > start_range and < end_range, deleted_at is null, now < end_time -> derive pending percent)
  ## active_completed/completed - (progress_count == end_range, deleted_at is null)
  ## failed - (now > end_time, not set to started -> progress_count == start_range)
  ## cancelled - (now > end_time, not set to started -> progress_count <= end_range, set to cancelled)

  ## computed/derived status
  ## not_started - (now == start_time, not set to started -> progress_count == start_range)
  ## not_started and deleted - (now == start_time, not set to started -> progress_count == start_range, deleted_at is not null)
  ## active_pending_overdue/overdue - (set to started, progress_count > start_range and < end_range, deleted_at is null, now > end_time -> derive pending percent)
  ## overdue_deleted - (set to started, progress_count > start_range and < end_range, deleted_at is not null, now > end_time -> derive pending percent)
  ## failed_deleted - (now > end_time, not set to started -> progress_count == start_range, deleted_at is not null)
  ## cancelled_deleted - (now > end_time, not set to started -> progress_count == start_range, set to cancelled, deleted is not null)

  ## compute email notification
  ## time has reached - (start_time == now_time)
  ## finish up - (end_time - now)
  ## time has passed - (now - end_time)
  ## completed
  ## not started yet
  ## failed


class TodoUpdate(BaseModel):
  todo: Optional[str] = Field(
    default=None, description="Updated title or summary of the todo item"
  )
  description: Optional[str] = Field(
    default=None, description="Updated detailed notes or context for the todo item"
  )
  todo_status: Optional[TodoStatus] = Field(
    default=None, description="Updated stored lifecycle status of the todo"
  )


class Todo(TodoBase):
  model_config = ConfigDict(from_attributes=True)

  id: uuid.UUID = Field(description="Unique identifier of the todo item")
  todo_status: TodoStatus = Field(description="Stored lifecycle status of the todo")
  effective_status: str | None = Field(
    default=None,
    description="Computed status derived from stored status, progress, schedule, and deletion state",
  )
  is_deleted: bool = Field(
    default=False, description="Whether the todo has been soft-deleted"
  )

  start_date: datetime | None = Field(
    default=None, description="Scheduled start timestamp for the todo"
  )
  end_date: datetime | None = Field(
    default=None, description="Scheduled end or due timestamp for the todo"
  )
  created_at: datetime = Field(description="Timestamp when the todo was created")
  updated_at: datetime = Field(description="Timestamp when the todo was last updated")

  start_range: int | None = Field(
    default=None, description="Starting progress threshold for the progress range"
  )
  end_range: int | None = Field(
    default=None, description="Ending or completion threshold for the progress range"
  )
  progress_count: int | None = Field(
    default=None, description="Current numeric progress value"
  )
  progress_label: Label | None = Field(
    default=None, description="Color label representing the current progress tier"
  )
  pending_percent: float | None = Field(
    default=None, description="Derived percentage of remaining work before completion"
  )


class TodoList(BaseModel):
  items: list[Todo] = Field(description="List of todos returned for the current page")
  limit: int = Field(description="Maximum number of todos requested per page")
  offset: int = Field(description="Number of matching todos skipped before this page")
  count: int = Field(description="Number of todos returned in the current page")
  total: int = Field(
    description="Total number of todos matching the query filters across all pages"
  )


class TodoProgress(TodoBase):
  id: uuid.UUID = Field(description="Unique identifier of the todo item")
  todo_status: TodoStatus = Field(
    description="Current stored lifecycle status of the todo"
  )
  progress_id: uuid.UUID = Field(description="Unique identifier of the progress record")
  progress_count: int = Field(description="Current numeric progress value")
  start_range: int = Field(
    description="Starting progress threshold for the progress range"
  )
  end_range: int = Field(
    description="Ending or completion threshold for the progress range"
  )


class SummaryCounts(BaseModel):
  completed: int = Field(default=0, description="Count of completed todos")
  pending: int = Field(default=0, description="Count of pending or open todos")


class TodoAnalytics(BaseModel):
  all_time_created: int = Field(
    default=0, description="Total number of todos created across all time"
  )
  active_total: int = Field(default=0, description="Total number of non-deleted todos")
  pending_active: int = Field(
    default=0,
    description="Active todos in a non-completed open/pending state; matches pending_active.label('pending_active') if added to select()",
  )
  deleted_total: int = Field(
    default=0, description="Total number of soft-deleted todos"
  )
  deleted_after_completion: int = Field(
    default=0,
    description="Number of todos deleted after reaching completed status",
  )
  abandoned_incomplete: int = Field(
    default=0,
    description="Number of todos deleted without being completed",
  )
  completion_rate_pct: float | None = Field(
    default=None,
    description="Percentage of active todos that are completed",
  )
  deletion_rate_pct: float | None = Field(
    default=None,
    description="Percentage of all-time created todos that have been deleted",
  )
  null_deleted_flag_count: int = Field(
    default=0,
    description="Count of active records where deleted_at is null",
  )
  null_completed_flag_count: int = Field(
    default=0,
    description="Count of records where stored todo_status is null",
  )


class TodoSummary(BaseModel):
  summary: SummaryCounts = Field(
    description="High-level completed and pending todo counts"
  )
  analytics: TodoAnalytics = Field(
    description="Detailed lifecycle and completion analytics for the user"
  )
  todo_list: list[Todo] = Field(
    description="List of todos included in the summary response"
  )


class PageQuery(BaseModel):
  offset: int = Field(
    default=0, ge=0, description="Number of records to skip before returning results"
  )
  limit: int = Field(
    default=5, ge=1, description="Maximum number of records to return per page"
  )


class TodoStateQuery(BaseModel):
  todo_status: Optional[TodoStatus] = Field(
    default=None, description="Filter by stored or lifecycle todo status"
  )
  effective_status: Optional[str] = Field(
    default=None,
    description="Filter by computed status (e.g., pending, not_started, started, overdue, failed, cancelled, completed)",
  )
  progress_label: Optional[Label] = Field(
    default=None, description="Filter by progress label tier"
  )
  deleted: Optional[bool] = Field(
    default=False, description="Show soft-deleted todos instead of active"
  )
  search: Optional[str] = Field(
    default=None,
    min_length=1,
    max_length=120,
    description="Case-insensitive match on todo title or description",
  )


class ReminderFrequency(str, Enum):
  NONE = "none"
  DAILY = "daily"
  WEEKLY = "weekly"
  MONTHLY = "monthly"


class TodoSettingsBase(BaseModel):
  reminder: bool = Field(description="Whether reminders are enabled for the todo")


class TodoSettingsUpdate(TodoSettingsBase):
  reminder_frequency: Optional[ReminderFrequency] = Field(
    default=None, description="Updated recurrence interval for reminders"
  )
  remind_at: Optional[datetime] = Field(
    default=None, description="Updated timestamp for the next scheduled reminder"
  )


class TodoSettings(TodoSettingsBase):
  reminder_frequency: ReminderFrequency = Field(
    description="Recurrence interval for reminders"
  )
  remind_at: datetime = Field(description="Timestamp for the next scheduled reminder")

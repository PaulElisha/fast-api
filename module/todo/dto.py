import uuid
from datetime import datetime
from enum import Enum
from typing import (
  Optional,
)

from pydantic import (
  BaseModel,
  ConfigDict,
  Field,
)


class TodoBase(BaseModel):
  todo: str
  description: str


class TodoCreate(TodoBase):
  pass


class TodoUpdate(BaseModel):
  todo: Optional[str] = None
  description: Optional[str] = None
  completed: Optional[bool] = None


class Todo(TodoBase):
  model_config = ConfigDict(from_attributes=True)
  id: uuid.UUID
  completed: bool
  created_at: datetime
  updated_at: datetime


class SummaryCounts(BaseModel):
  completed: int = 0
  pending: int = 0


class TodoAnalytics(BaseModel):
  all_time_created: int = 0
  active_total: int = 0
  active_completed: int = 0
  active_pending: int = 0
  deleted_total: int = 0
  deleted_after_completion: int = 0
  abandoned_incomplete: int = 0
  completion_rate_pct: float | None = None
  deletion_rate_pct: float | None = None
  null_deleted_flag_count: int = 0
  null_completed_flag_count: int = 0


class TodoSummary(BaseModel):
  summary: SummaryCounts
  analytics: TodoAnalytics
  todo_list: list[Todo]


class PageQuery(BaseModel):
  offset: int = Field(default=0, ge=0)
  limit: int = Field(default=5, ge=1)


class TodoStateQuery(BaseModel):
  completed: Optional[bool] = Field(
    default=None, description="Show soft-deleted todos instead of active"
  )
  deleted: Optional[bool] = Field(
    default=False, description="Show soft-deleted todos instead of active"
  )


class ReminderFrequency(str, Enum):
  NONE = "none"
  DAILY = "daily"
  WEEKLY = "weekly"
  MONTHLY = "monthly"


class TodoSettingsBase(BaseModel):
  reminder: bool


class TodoSettingsUpdate(TodoSettingsBase):
  reminder_frequency: Optional[ReminderFrequency] = None
  remind_at: Optional[datetime] = None


class TodoSettings(TodoSettingsBase):
  reminder_frequency: ReminderFrequency
  remind_at: datetime

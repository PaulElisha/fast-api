import uuid

from sqlalchemy import (
  UUID,
  Boolean,
  CheckConstraint,
  Column,
  DateTime,
  Enum,
  ForeignKey,
  Index,
  String,
  Table,
  Text,
  func,
  text,
)

from config.db_config import (
  metadata,
)
from module.todo.dto import ReminderFrequency

allowed_frequencies = ", ".join(f"'{item.value}'" for item in ReminderFrequency)

todos = Table(
  "todos",
  metadata,
  Column(
    "id",
    UUID(as_uuid=True),
    primary_key=True,
    default=uuid.uuid4,
  ),
  Column(
    "user_id",
    UUID(as_uuid=True),
    ForeignKey("users.id", ondelete="CASCADE"),
    nullable=False,
  ),
  Column(
    "todo",
    String(255),
    nullable=False,
  ),
  Column(
    "description",
    Text,
    nullable=False,
  ),
  Column(
    "completed",
    Boolean,
    nullable=False,
    default=False,
  ),
  Column(
    "start_date",
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
  ),
  Column(
    "end_date",
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
  ),
  Column(
    "created_at",
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
  ),
  Column(
    "updated_at",
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
    onupdate=func.now(),
  ),
  Column(
    "deleted_at",
    DateTime(timezone=True),
    nullable=True,
  ),
  Index(
    "uq_todos_todo_user_id_active",
    "todo",
    "user_id",
    unique=True,
    postgresql_where=text("deleted_at IS NULL"),
  ),
  Index(
    "ix_todos_active_user_completed_created",
    "user_id",
    "completed",
    text("created_at DESC"),
    postgresql_where=text("deleted_at IS NULL"),
  ),
  Index(
    "ix_todos_deleted_user_completed_created",
    "user_id",
    "completed",
    text("created_at DESC"),
    postgresql_where=text("deleted_at IS NOT NULL"),
  ),
  Index(
    "ix_todos_user_analytics_covering",
    "user_id",
    postgresql_include=["deleted_at", "completed", "created_at", "updated_at"],
  ),
)


todo_settings = Table(
  "todo_settings",
  metadata,
  Column(
    "id",
    UUID(as_uuid=True),
    primary_key=True,
    default=uuid.uuid4,
  ),
  Column(
    "todo_id",
    UUID(as_uuid=True),
    ForeignKey("todos.id", ondelete="CASCADE"),
  ),
  Column(
    "reminder",
    Boolean,
    nullable=False,
  ),
  Column(
    "reminder_frequency",
    Enum(
      ReminderFrequency,
      name="reminder_frequency_enum",
      native_enum=False,
      validate_strings=True,
      create_constraint=False,
      values_callable=lambda enum_cls: [member.value for member in enum_cls],
    ),
    CheckConstraint(
      f"reminder_frequency IN ({allowed_frequencies})",
      name="ck_todo_settings_reminder_frequency_valid",
    ),
    nullable=False,
  ),
  Column(
    "remind_at",
    DateTime(timezone=True),
    nullable=True,
  ),
  CheckConstraint(
    "(reminder IS TRUE) OR (reminder_frequency = 'none' AND remind_at IS NULL)",
    name="ck_todo_settings_reminder_required_for_schedule",
  ),
)

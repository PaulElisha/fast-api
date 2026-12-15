import uuid

from sqlalchemy import (
  UUID,
  BigInteger,
  Boolean,
  Column,
  DateTime,
  String,
  Table,
  func,
)

from config.db_config import (
  metadata,
)

users = Table(
  "users",
  metadata,
  Column(
    "id",
    UUID(as_uuid=True),
    primary_key=True,
    default=uuid.uuid4,
  ),
  Column(
    "username",
    String(255),
    nullable=False,
  ),
  Column(
    "email",
    String(255),
    nullable=False,
    unique=True,
  ),
  Column(
    "email_token",
    String(255),
    nullable=True,
  ),
  Column(
    "email_token_ms",
    BigInteger,
    nullable=True,
  ),
  Column(
    "email_verified",
    Boolean,
    nullable=True,
  ),
  Column(
    "password",
    String(255),
    nullable=False,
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
)

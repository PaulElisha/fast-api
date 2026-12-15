import uuid

from sqlalchemy import (
  UUID,
  BigInteger,
  Column,
  DateTime,
  ForeignKey,
  Index,
  Table,
  Text,
  func,
)

from config.db_config import (
  metadata,
)

auth_tokens = Table(
  "auth_tokens",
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
    "access_token",
    Text,
    nullable=False,
  ),
  Column(
    "access_token_ms",
    BigInteger,
    nullable=False,
    default=1800,
  ),
  Column(
    "refresh_token",
    Text,
    nullable=False,
  ),
  Column(
    "refresh_token_ms",
    BigInteger,
    nullable=True,
    default=604800,
  ),
  Column(
    "created_at",
    DateTime(timezone=True),
    nullable=False,
    server_default=func.now(),
  ),
  Column(
    "deleted_at",
    DateTime(timezone=True),
    nullable=True,
  ),
  Index(
    "ix_refresh_tokens_user_created_id",
    "user_id",
    "refresh_token",
    "created_at",
    "id",
  ),
)

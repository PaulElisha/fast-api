import uuid

from fastapi import status
from sqlalchemy import (
  func,
  select,
  update,
)

from config.db import db
from module.user.dto import User, UserUpdate
from module.user.schema import users
from shared.response import (
  APIResponse,
  Error,
  ErrorResponse,
  Result,
  format_error,
)


async def get_profile(user_id: uuid.UUID) -> Result[User]:
  try:
    row = await db.query_one(select(users).where(users.c.id == user_id))
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason=format_error(e))
    )

  if not row:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason="User not found")
    )

  return APIResponse(message="Fetched", data=User.model_validate(row))


async def update_user(input: UserUpdate, user: User) -> Result[User]:
  try:
    row = await db.query_one(select(users).where(users.c.id == user.id))
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason=format_error(e))
    )

  if not row:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason="User not found")
    )

  updates = input.model_dump(exclude_unset=True, exclude_none=True)

  if not updates:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_400_BAD_REQUEST,
        reason="[Validation]: No fields to update",
      )
    )

  try:
    row = await db.query_one(
      update(users).where(users.c.id == user.id).values(**updates).returning(users)
    )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  if row is None:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_404_NOT_FOUND, reason="[Failed]: User update failed"
      )
    )

  return APIResponse(
    message="Updated",
    data=User.model_validate(row),
  )

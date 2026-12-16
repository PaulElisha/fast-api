from datetime import datetime, timezone

from fastapi import BackgroundTasks, status
from sqlalchemy import (
  and_,
  func,
  or_,
  select,
  update,
)
from sqlalchemy.dialects.postgresql import (
  insert as pg_insert,
)

from config.db import db
from module.auth.dto import (
  AuthPayload,
  PasswordData,
)
from module.auth.helper import RefreshOptions, create_auth_tokens
from module.auth.schema import auth_tokens
from module.auth.util import (
  create_email_payload,
  hash_password,
  verify_password,
)
from module.email.tasks import send_mail_task
from module.user.dto import (
  User,
  UserCreate,
  UserLogin,
)
from module.user.schema import users
from shared.get_template import get_template
from shared.response import (
  APIResponse,
  Error,
  ErrorResponse,
  Result,
  format_error,
)

register_path = "module/email/templates/otp_email.html"
verify_path = "module/email/templates/verification_email.html"


async def sign_up(input: UserCreate, task_q: BackgroundTasks) -> Result[User]:
  try:
    user = await db.query_one(
      select(users).where(
        or_(users.c.email == input.email, users.c.username == input.username)
      )
    )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  if user:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_409_CONFLICT,
        field="email or username",
        reason="[Conflict]: Email or Username already exists",
      )
    )

  password_hash = hash_password(input.password)
  email_payload = create_email_payload()
  if isinstance(email_payload, ErrorResponse):
    return ErrorResponse(
      detail=Error(code=status.HTTP_401_UNAUTHORIZED, reason=email_payload.detail)
    )
  try:
    user = await db.query_one(
      pg_insert(users)
      .values(
        username=input.username,
        email=input.email,
        password=password_hash,
        email_token=email_payload.get("otp"),
        email_token_ms=email_payload.get("expiry"),
      )
      .on_conflict_do_nothing(index_elements=["email"])
      .returning(users)
    )

    if user is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_400_BAD_REQUEST,
          reason="[User creation]: Failed to create user",
        )
      )
    user_validated = User.model_validate(user)
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_204_NO_CONTENT, reason=format_error(e))
    )

  html = get_template(
    register_path,
    {
      "otp": user.email_token,
    },
  )

  send_mail_task.delay(
    emails=[user.email],
    subject="Registration Confirmed! Email OTP Verification",
    message=html,
  )

  return APIResponse(message="Created", data=user_validated)


async def verify_email(token: str) -> Result[AuthPayload]:
  now = int(datetime.now(timezone.utc).timestamp())
  try:
    user_row = await db.query_one(
      (
        select(users).where(
          and_(
            users.c.email_token == token,
            users.c.email_token_ms > now,
          )
        )
      )
    )

    if not user_row:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_408_REQUEST_TIMEOUT,
          field="email_token",
          reason="[Timeout]: Email token expired",
        )
      )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  try:
    verified_user = await db.query_one(
      update(users)
      .where(and_(users.c.id == user_row.id, users.c.email_verified.is_not(True)))
      .values(
        email_token=None,
        email_token_ms=None,
        email_verified=True,
        updated_at=func.now(),
      )
      .returning(users)
    )

    if not verified_user:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_408_REQUEST_TIMEOUT,
          field="email",
          reason="[Verification Failed]: Email verification failed",
        )
      )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  auth_token = await create_auth_tokens(user_row.id, RefreshOptions(do_refresh=True))

  html: str = get_template(verify_path)

  send_mail_task.delay(
    emails=[verified_user.email],
    subject="Email Verification Confirmation",
    message=html,
  )

  return auth_token


async def sign_in(input: UserLogin) -> Result[AuthPayload]:
  try:
    user_row = await db.query_one(
      select(users).where(
        or_(users.c.email == input.email, users.c.username == input.username)
      )
    )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason=format_error(e))
    )

  if not user_row:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_404_NOT_FOUND,
        field="email",
        reason="[Not Found]: User with Email or Username not found",
      )
    )
  if not verify_password(input.password, user_row.password):
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_401_UNAUTHORIZED,
        field="password",
        reason="[Unauthorized]: Invalid user",
      )
    )

  auth_token = await create_auth_tokens(user_row.id, RefreshOptions(do_refresh=True))
  if isinstance(auth_token, ErrorResponse):
    return auth_token

  if isinstance(auth_token, APIResponse):
    return auth_token

  return APIResponse(
    message="Logged in", data=AuthPayload.model_validate(auth_token.data)
  )


async def refresh_login(refresh_token: str) -> Result[AuthPayload]:
  now = int(datetime.now(timezone.utc).timestamp())
  try:
    auth_row = await db.query_one(
      select(auth_tokens).where(
        and_(
          auth_tokens.c.refresh_token == refresh_token,
          auth_tokens.c.refresh_token_ms > now,
        )
      )
    )

    if not auth_row:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND,
          field="refresh_token",
          reason="[Auth]:Auth credentials not found",
        )
      )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_400_BAD_REQUEST, reason=format_error(e))
    )

  user_auth_tokens = await create_auth_tokens(
    auth_row.user_id, RefreshOptions(do_refresh=False, refresh_token=refresh_token)
  )

  if isinstance(user_auth_tokens, ErrorResponse):
    return user_auth_tokens

  return user_auth_tokens


async def change_password(data: PasswordData, user: User) -> Result[User]:
  try:
    row = await db.query_one(select(users).where(users.c.id == user.id))
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_404_NOT_FOUND, reason=format_error(e))
    )

  if not row:
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_404_NOT_FOUND,
        reason="[Not Found]: User not found",
      )
    )

  if not verify_password(data.old_password, row.password):
    return ErrorResponse(
      detail=Error(
        code=status.HTTP_401_UNAUTHORIZED,
        field="password",
        reason="[Unauthorized]: Invalid user",
      )
    )

  new_password_hash = hash_password(data.new_password)
  try:
    updated_row = await db.query_one(
      update(users)
      .where(users.c.id == user.id)
      .values(password=new_password_hash, updated_at=func.now())
      .returning(users)
    )

    if updated_row is None:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND, reason="[Failed]: Password update failed"
        )
      )
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_500_INTERNAL_SERVER_ERROR, reason=format_error(e))
    )

  return APIResponse(message="Updated", data=updated_row)

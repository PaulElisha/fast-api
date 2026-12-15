import secrets
import uuid
from datetime import (
  datetime,
  timedelta,
  timezone,
)

import jwt
from fastapi import (
  HTTPException,
  Request,
  Response,
  status,
)
from jwt import PyJWTError
from pwdlib import PasswordHash
from sqlalchemy import select

from config.db import db
from config.env import settings
from module.user.schema import users
from shared.response import (
  Error,
  ErrorResponse,
  format_error,
)

pwd = PasswordHash.recommended()


def hash_password(password: str):
  try:
    return pwd.hash(password)
  except Exception as e:
    return ErrorResponse(detail=Error(reason=format_error(e)))


def verify_password(password: str, hash: str):
  try:
    return pwd.verify(password, hash)
  except Exception as e:
    return ErrorResponse(detail=Error(reason=format_error(e)))


def create_email_payload():
  email_token_ms = datetime.now(timezone.utc) + timedelta(seconds=settings.EMAIL_MS)
  entropy = f"{secrets.randbelow(1_000_000):06d}"

  return {"otp": entropy, "expiry": int(email_token_ms.timestamp())}


def create_access_token(user_id: uuid.UUID):
  auth_exp_ms = datetime.now(timezone.utc) + timedelta(seconds=settings.AUTH_MS)
  payload = {
    "sub": str(user_id),
    "exp": int(auth_exp_ms.timestamp()),
  }

  try:
    access_token = jwt.encode(payload, settings.JWT_SECRET, settings.ALG)
  except PyJWTError as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_401_UNAUTHORIZED, reason=format_error(e))
    )

  return {"access_token": access_token, "expiry": int(auth_exp_ms.timestamp())}


def create_refresh_token(user_id: uuid.UUID):
  refresh_exp_ms = datetime.now(timezone.utc) + timedelta(seconds=settings.REFRESH_MS)
  payload = {
    "sub": str(user_id),
    "exp": int(refresh_exp_ms.timestamp()),
  }

  try:
    token = jwt.encode(payload, settings.REFRESH_SECRET, settings.ALG)
  except PyJWTError as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_401_UNAUTHORIZED, reason=format_error(e))
    )

  return {"refresh_token": token, "expiry": int(refresh_exp_ms.timestamp())}


def decode_token(token: str):
  try:
    decoded = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.ALG])
  except PyJWTError as e:
    print(e)
    return ErrorResponse(
      detail=Error(
        reason=format_error(e),
      )
    )

  if not isinstance(decoded, dict):
    return ErrorResponse(
      detail=Error(
        reason="[Payload]: Invalid authorization payload",
      )
    )

  sub = decoded.get("sub")
  expiry = decoded.get("exp")

  if not isinstance(sub, str) or not isinstance(expiry, int):
    return ErrorResponse(
      detail=Error(
        reason="[Validation]: Payload validation failed",
      )
    )

  return {"user_id": uuid.UUID(sub), "expiry": expiry}


async def is_auth(
  request: Request,
  response: Response,
):
  try:
    auth = request.headers.get("authorization")
    if not auth:
      response.status_code = status.HTTP_403_FORBIDDEN
      raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="[Unauthorized]: No auth header",
      )
    token = auth.split(" ")[1]
    payload = decode_token(token)
    if isinstance(payload, ErrorResponse):
      raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED, detail=payload.detail
      )

    user_id = payload.get("user_id")
    expiry = payload.get("expiry")

    if not isinstance(user_id, uuid.UUID) or not isinstance(expiry, int):
      raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="[Validation]: Payload validation failed",
      )

    current_time = datetime.now(timezone.utc).timestamp()
    if current_time > expiry:
      raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="[Session]:Session expired",
      )

    user = await db.query_one(select(users).where(users.c.id == user_id))
  except Exception as e:
    raise HTTPException(
      status_code=status.HTTP_401_UNAUTHORIZED, detail=format_error(e)
    )
  return user

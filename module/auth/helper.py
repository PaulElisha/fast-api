import uuid
from datetime import datetime, timezone
from operator import and_
from typing import Optional

from fastapi import status
from pydantic import BaseModel
from sqlalchemy import insert as pg_insert
from sqlalchemy import select, update

from config.db import db
from module.auth.dto import AuthPayload
from module.auth.schema import auth_tokens
from module.auth.util import (
  create_access_token,
  create_refresh_token,
)
from shared.response import (
  APIResponse,
  Error,
  ErrorResponse,
  Result,
  format_error,
)


class RefreshOptions(BaseModel):
  do_refresh: Optional[bool] = None
  refresh_token: Optional[str] = None


async def create_auth_tokens(
  user_id: uuid.UUID,
  opts: RefreshOptions,
) -> Result[AuthPayload]:
  try:
    if opts.do_refresh is False:
      row = await db.query_one(
        select(auth_tokens.c.refresh_token_ms).where(
          and_(
            auth_tokens.c.user_id == user_id,
            auth_tokens.c.refresh_token == opts.refresh_token,
          )
        )
      )

      if not row:
        return ErrorResponse(detail=Error(reason="[Auth]: Refresh Token not found "))

      current_time = datetime.now(timezone.utc).timestamp()
      if current_time > row.refresh_token_ms:
        return ErrorResponse(detail=Error(reason="[Auth]: Refresh token expired"))

      access_token_payload = create_access_token(user_id)

      if isinstance(access_token_payload, ErrorResponse):
        return access_token_payload

      try:
        user_auth = await db.query_one(
          update(auth_tokens)
          .where(auth_tokens.c.user_id == user_id)
          .values(
            access_token=access_token_payload.get("access_token"),
            access_token_ms=access_token_payload.get("expiry"),
          )
          .returning(auth_tokens)
        )

        if not user_auth:
          return ErrorResponse(
            detail=Error(
              code=status.HTTP_404_NOT_FOUND,
              field="auth_token",
              reason="[Auth]:Auth credentials failed",
            )
          )

        auth_payload_validated = AuthPayload.model_validate(user_auth)
      except Exception as e:
        return ErrorResponse(
          detail=Error(
            code=status.HTTP_400_BAD_REQUEST,
            reason=format_error(e),
          )
        )

      return APIResponse(message="Logged in", data=auth_payload_validated)

    access_token_payload = create_access_token(user_id)

    if isinstance(access_token_payload, ErrorResponse):
      return access_token_payload

    refresh_token_payload = create_refresh_token(user_id)

    if isinstance(refresh_token_payload, ErrorResponse):
      return refresh_token_payload

    user_auth_token = await db.query_one(
      (
        pg_insert(auth_tokens).values(
          user_id=user_id,
          access_token=access_token_payload.get("access_token"),
          access_token_ms=access_token_payload.get("expiry"),
          refresh_token=refresh_token_payload.get("refresh_token"),
          refresh_token_ms=refresh_token_payload.get("expiry"),
        )
      ).returning(auth_tokens)
    )

    if not user_auth_token:
      return ErrorResponse(
        detail=Error(
          code=status.HTTP_404_NOT_FOUND,
          field="auth_token",
          reason="[Auth]:Auth credentials failed",
        )
      )
    auth_validated = AuthPayload.model_validate(user_auth_token)
  except Exception as e:
    return ErrorResponse(
      detail=Error(code=status.HTTP_401_UNAUTHORIZED, reason=format_error(e))
    )
  return APIResponse(message="Logged in", data=auth_validated)

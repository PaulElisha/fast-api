from fastapi import (
  APIRouter,
  BackgroundTasks,
  Depends,
)

from module.auth import (
  controller,
)
from module.auth.dto import (
  AuthPayload,
  PasswordData,
)
from module.auth.util import is_auth
from module.user.dto import (
  User,
  UserCreate,
  UserLogin,
)
from shared.response import Result

router = APIRouter(
  prefix="/api/v1/auth",
  tags=["auth"],
)


@router.post("/sign-up", response_model=Result[User])
async def sign_up(input: UserCreate, task_q: BackgroundTasks) -> Result[User]:
  return await controller.sign_up(input, task_q)


@router.get("/verify-email", response_model=Result[AuthPayload])
async def verify_email(token: str):
  return await controller.verify_email(token)


@router.get("/refresh-login", response_model=Result[AuthPayload])
async def refresh_login(refresh_token: str):
  return await controller.refresh_login(refresh_token)


@router.post("/sign-in", response_model=Result[AuthPayload])
async def sign_in(input: UserLogin):
  return await controller.sign_in(input)


@router.put("/change-password", response_model=Result[User])
async def change_password(data: PasswordData, user: User = Depends(is_auth)):
  return await controller.change_password(data, user)

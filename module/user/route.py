from fastapi import APIRouter, Depends

from module.auth.util import is_auth
from module.user import controller
from module.user.dto import User, UserUpdate
from shared.response import Result

router = APIRouter(prefix="/api/v1/user", tags=["user"])


@router.get("/profile", response_model=Result[User])
async def get_profile(
  user: User = Depends(is_auth),
) -> Result[User]:
  return await controller.get_profile(
    user.id,
  )


@router.put("/profile/update", response_model=Result[User])
async def update_user(input: UserUpdate, user: User = Depends(is_auth)) -> Result[User]:
  return await controller.update_user(input, user)

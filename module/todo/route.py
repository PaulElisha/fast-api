import uuid
from typing import (
  Annotated,
)

from fastapi import (
  APIRouter,
  Depends,
  Query,
  status,
)

from module.auth.util import is_auth
from module.todo import (
  controller,
)
from module.todo.dto import (
  PageQuery,
  Todo,
  TodoAnalytics,
  TodoCreate,
  TodoListResponse,
  TodoProgress,
  TodoSettings,
  TodoSettingsUpdate,
  TodoStateQuery,
  TodoUpdate,
)
from module.user.dto import User
from shared.response import Result

router = APIRouter(
  prefix="/api/v1/todo",
  tags=["todo"],
)


@router.get("/analytics", response_model=Result[TodoAnalytics])
async def todo_analytics(
  user: User = Depends(is_auth),
):
  return await controller.get_todo_analytics(user)


@router.get("/{todo_id}", response_model=Result[Todo])
async def get_todo(todo_id: uuid.UUID, user: User = Depends(is_auth)):
  print
  return await controller.get_todo(todo_id, user)


@router.get("", response_model=Result[TodoListResponse])
async def get_todos(
  param: Annotated[TodoStateQuery, Query()],
  pagination: Annotated[PageQuery, Query()],
  user: User = Depends(is_auth),
):
  """
  Retrieve paginated todos alongside summary counts and user productivity analytics.

  ### Filter Combinations (Matches Analytics Cards)

  | Analytics Metric | Query Parameters | Description |
  | :--- | :--- | :--- |
  | **Active Total** | `GET /todos` *(default)* | All active (non-deleted) todos |
  | **Active Completed** | `GET /todos?completed=true` | Active todos marked as done |
  | **Active Pending** | `GET /todos?completed=false` | Active todos still in progress |
  | **Deleted Total** | `GET /todos?deleted=true` | All soft-deleted todos in trash |
  | **Deleted After Completion** | `GET /todos?deleted=true&completed=true` | Todos completed before deletion |
  | **Abandoned Incomplete** | `GET /todos?deleted=true&completed=false` | Todos deleted while still pending |
  """
  return await controller.get_todos(pagination, param, user)


@router.post(
  "",
  response_model=Result[Todo],
  status_code=status.HTTP_201_CREATED,
)
async def create_todo(input: TodoCreate, user: User = Depends(is_auth)):
  return await controller.create_todo(input, user)


@router.post("/{todo_id}", response_model=Result[TodoProgress])
async def mark_todo_start(todo_id: uuid.UUID, user: User = Depends(is_auth)) -> Result:
  return await controller.mark_todo_start(todo_id, user)


@router.put("/{todo_id}", response_model=Result[Todo])
async def update_todo(
  todo_id: uuid.UUID,
  input: TodoUpdate,
  user: User = Depends(is_auth),
):
  return await controller.update_todo(todo_id, input, user)


@router.delete("/{todo_id}", response_model=Result[dict[str, uuid.UUID]])
async def delete_todo(
  todo_id: uuid.UUID,
  user: User = Depends(is_auth),
):
  return await controller.delete_todo(todo_id, user)


@router.put("/{todo_id}/settings", response_model=Result[TodoSettings])
async def update_todo_settings(
  todo_id: uuid.UUID, input: TodoSettingsUpdate, user: User = Depends(is_auth)
):
  return await controller.update_todo_settings(todo_id, input, user)

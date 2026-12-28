import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from module.auth.util import is_auth
from module.todo import controller
from module.todo.dto import (
  PageQuery,
  Todo,
  TodoAnalytics,
  TodoCreate,
  TodoList,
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
  """
  Retrieve user productivity analytics and summary counts.

  ### Filter Combinations (Matches Analytics Cards)

  | Analytics Metric | Query Parameters | Description |
  | :--- | :--- | :--- |
  | **Active Total** | `GET /todos` *(default)* | All active (non-deleted) todos |
  | **Active Completed** | `GET /todos?completed=true` | Active todos marked as done |
  | **Active Pending** | `GET /todos?completed=false` | Active todos still in progress |
  | **Deleted Total** | `GET /todos?deleted=true` | All soft-deleted todos in trash |
  | **Deleted After Completion** | `GET /todos?deleted=true&completed=true` | Todos completed before deletion |
  | **Abandoned Incomplete** | `GET /todos?deleted=true&completed=false` | Todos deleted while still pending |

  ### Frontend Note — Analytics
  - Group and count status breakdowns by `effective_status` rather than `todo_status`
    so summary metrics match live progress and overdue/failed states shown in lists.
  - Exclude soft-deleted items (`is_deleted: false`) from standard active/completion
    analytics unless reporting on trash/deleted/abandoned metrics (`deleted=true`).
  - Treat `start_range`, `end_range`, `progress_count`, `progress_label`, and
    `pending_percent` as nullable when calculating averages or progress ratios so
    unconfigured items do not skew results.
  - Keep status buckets and priority ordering aligned with the list endpoint for
    consistent dashboard cards and charts.
  """
  return await controller.get_todo_analytics(user)


@router.get("", response_model=Result[TodoList])
async def get_todos(
  param: Annotated[TodoStateQuery, Query()],
  pagination: Annotated[PageQuery, Query()],
  user: User = Depends(is_auth),
):
  """
  Retrieve paginated todos alongside summary counts.

  ### Filter Combinations (Matches Analytics Cards)

  | Analytics Metric | Query Parameters | Description |
  | :--- | :--- | :--- |
  | **Active Total** | `GET /todos` *(default)* | All active (non-deleted) todos |
  | **Active Completed** | `GET /todos?completed=true` | Active todos marked as done |
  | **Active Pending** | `GET /todos?completed=false` | Active todos still in progress |
  | **Deleted Total** | `GET /todos?deleted=true` | All soft-deleted todos in trash |
  | **Deleted After Completion** | `GET /todos?deleted=true&completed=true` | Todos completed before deletion |
  | **Abandoned Incomplete** | `GET /todos?deleted=true&completed=false` | Todos deleted while still pending |

  ### Frontend Note — Get Todos
  - Computed fields (`effective_status`, `start_range`, `end_range`, `progress_count`,
    `progress_label`, `pending_percent`, `is_deleted`) are dynamically derived at query
    time—do not send them in create/update payloads.
  - `effective_status` reflects the live state (e.g., `not_started`, `started`,
    `overdue`, `failed`, `pending`, `completed`, `cancelled`) and may differ from
    `todo_status`. Prefer `effective_status` for UI badges and status filtering.
  - `start_range`, `end_range`, `progress_count`, `progress_label`, and
    `pending_percent` may be `null` when progress tracking or ranges are not set—guard
    against `null` before rendering progress bars or percentages.
  - Results are sorted by `effective_status` priority (`overdue` -> `failed` ->
    `started` -> `not_started` -> `pending` -> `completed` -> `cancelled`), then by
    `created_at` descending.
  - Soft-deleted items are excluded by default (`deleted=false`). Use `deleted=true`
    and `completed=true|false` to match the filter combinations above.
  """
  return await controller.get_todos(pagination, param, user)


@router.post(
  "",
  response_model=Result[Todo],
  status_code=status.HTTP_201_CREATED,
)
async def create_todo(input: TodoCreate, user: User = Depends(is_auth)):
  return await controller.create_todo(input, user)


@router.put("/{todo_id}/start", response_model=Result[TodoProgress])
async def mark_todo_start(
  todo_id: uuid.UUID,
  user: User = Depends(is_auth),
) -> Result[TodoProgress]:
  return await controller.mark_todo_start(todo_id, user)


@router.put("/{todo_id}/settings", response_model=Result[TodoSettings])
async def update_todo_settings(
  todo_id: uuid.UUID,
  input: TodoSettingsUpdate,
  user: User = Depends(is_auth),
):
  return await controller.update_todo_settings(todo_id, input, user)


@router.get("/{todo_id}", response_model=Result[Todo])
async def get_todo(todo_id: uuid.UUID, user: User = Depends(is_auth)):
  return await controller.get_todo(todo_id, user)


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

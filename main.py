from fastapi import FastAPI, HTTPException, status
from fastapi.middleware.cors import (
  CORSMiddleware,
)
from sqlalchemy import text

from config.db import (
  db,
)
from config.env import (
  settings,
)
from module.auth.route import (
  router as auth_router,
)
from module.todo.route import (
  router as todo_router,
)
from module.user.route import router as user_router
from shared.response import format_error

app = FastAPI(
  title="Todo management API",
  version="1",
  description="An todo management and todo tracking system built with FastAPI",
)

app.add_middleware(
  CORSMiddleware,
  allow_origins=settings.CORS_ORIGIN,
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)


# @app.exception_handler(ItemNotFoundError)


@app.get("/health_check")
async def ping():
  db_status = "disconnected"
  try:
    result = await db.query_one(text("SELECT VERSION()"))
    db_status = "connected"
  except Exception as e:
    db_status = "disconnected"
    return HTTPException(
      status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
      detail=format_error(e),
    )

  return {
    "db_status": db_status,
    "message": "pong",
    "data": result,
  }


app.include_router(auth_router)
app.include_router(user_router)
app.include_router(todo_router)

import uuid
from datetime import datetime, timezone

from fastapi import HTTPException, status
from pydantic import BaseModel, EmailStr, TypeAdapter
from sqlalchemy import and_, select

from config.db import db
from module.email import mailer
from module.email.config import DIR
from module.email.dto import MessageData
from module.todo.dto import TodoStatus
from module.todo.schema import todos
from module.user.schema import users
from shared.get_template import get_template
from shared.response import format_error

active_cond = todos.c.deleted_at.is_(None)


class TodoDue(BaseModel):
  todo: str
  description: str
  start_date: datetime
  todo_status: TodoStatus
  user_id: uuid.UUID
  email: EmailStr


todo_adapter = TypeAdapter(list[TodoDue])


async def fetch_due_todos() -> list[TodoDue]:
  now_time = datetime.now(timezone.utc).timestamp()
  try:
    due_todos = await db.query_all(
      select(
        todos.c.todo,
        todos.c.description,
        todos.c.start_date,
        todos.c.todo_status,
        users.c.id,
        users.c.email,
      )
      .select_from(users.join(todos.c.user_id == users.c.id))
      .where(
        and_(
          todos.c.start_date <= now_time,
          todos.c.todo_status == TodoStatus.DEFAULT_PENDING.value,
          active_cond,
        )
      )
    )

    validated_todo_users = todo_adapter.validate_python(due_todos)

  except Exception as e:
    raise HTTPException(
      status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=format_error(e)
    )

  return validated_todo_users


async def notify_due(due_todos: list[TodoDue]):
  messages: list[tuple[str, MessageData]] = (
    [
      (
        row.email,
        MessageData(
          subject=f"Reminder: {row.todo}",
          message=get_template(
            f"{DIR}/due_todo_reminder.html",
            {
              "todo": row.todo,
              "description": row.description,
              "status": row.todo_status,
            },
          ),
        ),
      )
      for row in due_todos
    ]
    if due_todos
    else []
  )
  await mailer.send_mail(messages)

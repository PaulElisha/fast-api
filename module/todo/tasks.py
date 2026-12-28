import asyncio

from celery_worker import celery_app
from module.todo.helper import fetch_due_todos


@celery_app.task(
  nam="todos.notify_due_todos",
  bind=True,
  rate_limit="10/m",
  autoretry_for=(Exception,),
  retry_backoff=True,
  retry_backoff_max=60,
  max_retries=3,
)
def notify_due_todos(self):
  due_todos = fetch_due_todos()
  asyncio.run(notify_due_todos(due_todos))

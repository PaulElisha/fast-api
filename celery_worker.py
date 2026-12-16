from celery import Celery

from config.env import settings

celery_app = Celery(
  "worker",
  broker=settings.CELERY_BROKER_URL,
  backend=settings.CELERY_BACKEND_URL,
  include=[
    "module.email.tasks",
  ],
)

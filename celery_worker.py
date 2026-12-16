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


celery_app.conf.update(
  task_acks_late=True,
  task_reject_on_worker_lost=True,
  broker_transport_options={"visibility_timeout": 3600},
  result_serializer="json",
)

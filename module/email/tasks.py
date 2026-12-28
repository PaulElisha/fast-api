import asyncio

from celery_worker import celery_app
from module.email import mailer
from module.email.dto import MessageData


@celery_app.task(
  name="email.send_mail_task",
  bind=True,
  rate_limit="10/m",
  autoretry_for=(Exception,),
  retry_backoff=True,
  retry_backoff_max=60,
  max_retries=3,
)
def send_mail_task(self, email: str, subject: str, message: str) -> dict[str, str]:
  data = MessageData(subject=subject, message=message)
  return asyncio.run(mailer.send_mail([(email, data)]))


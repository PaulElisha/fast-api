import asyncio

from celery_worker import celery_app
from module.email.dto import MessageData
from module.email.mailer import send_mail


@celery_app.task(
  name="email.send_mail_task",
  bind=True,
  rate_limit="10/m",
  retry_backoff=True,
  retry_backoff_max=60,
  autoretry_for=(Exception,),
  max_retries=3,
)
def send_mail_task(
  self, emails: list[str], subject: str, message: str
) -> dict[str, str]:
  try:
    data = MessageData(subject=subject, message=message)
    return asyncio.run(send_mail(emails, data))
  except Exception as e:
    raise self.retry(exc=e, countdown=15)

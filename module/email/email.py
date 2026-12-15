from module.email.dto import MessageData
from fastapi_mail import FastMail, MessageSchema, MessageType

from module.email.config import config

fm = FastMail(config)


async def send_mail(emails: list[str], data: MessageData) -> dict[str, str]:

  message = MessageSchema(
    subject=data.subject,
    recipients=emails,
    body=data.html,
    subtype=MessageType.html,
  )

  await fm.send_message(message)
  return {"message": "email has been sent"}

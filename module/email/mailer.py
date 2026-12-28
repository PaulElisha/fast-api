from fastapi_mail import FastMail, MessageSchema, MessageType

from module.email.config import config
from module.email.dto import MessageData

fm = FastMail(config)


async def send_mail(messages: list[tuple[str, MessageData]]) -> dict[str, str]:

  for email, message_data in messages:
    message = MessageSchema(
      subject=message_data.subject,
      recipients=email,
      body=message_data.message,
      subtype=MessageType.html,
    )

    await fm.send_message(message)
  return {"message": "email has been sent"}

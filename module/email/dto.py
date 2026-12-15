from pydantic import BaseModel


class MessageData(BaseModel):
  subject: str
  html: str

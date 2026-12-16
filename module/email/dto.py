from pydantic import BaseModel


class MessageData(BaseModel):
  subject: str
  message: str

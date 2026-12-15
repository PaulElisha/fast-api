from pydantic import BaseModel


class PasswordData(BaseModel):
  old_password: str
  new_password: str


class AuthPayload(BaseModel):
  access_token: str
  refresh_token: str

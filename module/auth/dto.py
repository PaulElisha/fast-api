from pydantic import BaseModel, Field


class PasswordData(BaseModel):
  old_password: str = Field(description="Current password of the user for verification")
  new_password: str = Field(description="New password to replace the current password")


class AuthPayload(BaseModel):
  access_token: str = Field(
    description="Short-lived token used to authenticate API requests"
  )
  refresh_token: str = Field(
    description="Long-lived token used to obtain a new access token"
  )

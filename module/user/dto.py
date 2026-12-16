import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field


class UserBase(BaseModel):
  username: str = Field(description="Unique username for the user account")
  email: str = Field(description="Email address associated with the user account")


class UserCreate(UserBase):
  password: str = Field(
    description="Plaintext password to be hashed when creating the account"
  )


class UserLogin(BaseModel):
  username: Optional[str] = Field(
    default=None, description="Username used to sign in, if logging in by username"
  )
  email: Optional[str] = Field(
    default=None, description="Email address used to sign in, if logging in by email"
  )
  password: str = Field(description="Account password for authentication")


class UserUpdate(BaseModel):
  username: Optional[str] = Field(
    default=None, description="Updated username for the user account"
  )
  email: Optional[str] = Field(
    default=None, description="Updated email address for the user account"
  )


class User(UserBase):
  model_config = ConfigDict(from_attributes=True)

  id: uuid.UUID = Field(description="Unique identifier of the user")
  created_at: datetime = Field(
    description="Timestamp when the user account was created"
  )
  updated_at: datetime = Field(
    description="Timestamp when the user account was last updated"
  )

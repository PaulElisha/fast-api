import uuid
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict


class UserBase(BaseModel):
  username: str
  email: str


class UserCreate(UserBase):
  password: str


class UserLogin(BaseModel):
  username: Optional[str] = None
  email: Optional[str] = None
  password: str


class UserUpdate(BaseModel):
  username: Optional[str] = None
  email: Optional[str] = None


class User(UserBase):
  model_config = ConfigDict(from_attributes=True)
  id: uuid.UUID
  created_at: datetime
  updated_at: datetime

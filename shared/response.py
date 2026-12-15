import re
from typing import Generic, List, Optional, TypeVar, Union

from pydantic import BaseModel, Field

T = TypeVar("T")
E = TypeVar("E")


class APIResponse(BaseModel, Generic[T]):
  status: bool = Field(
    default=True,
    description="API response status",
  )
  message: str = Field(description="API response message")
  data: Optional[Union[T, List[T]]] = Field(
    default=None, description="API response payload"
  )


class Error(BaseModel):
  code: Optional[int] = Field(default=None, description="API error code")
  field: Optional[str] = Field(default=None, description="Invalid input field, if any")
  reason: str = Field(description="explanation")


class ErrorResponse(BaseModel, Generic[E]):
  status: bool = Field(
    default=False,
    description="The response status is either True or False",
  )
  detail: E = Field(description="Error payload")


type Result[T, E = Error] = APIResponse[T] | ErrorResponse[E]


def format_error(e: BaseException):
  exc = e.__cause__ or e.__context__ or e
  raw: str = str(exc).strip()
  reason = re.sub(r"\s+", " ", raw)
  return reason

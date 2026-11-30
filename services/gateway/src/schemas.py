"""Request and response bodies of the gateway API."""

import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Credentials(_Body):
    email: EmailStr
    # Upper bound stops very long inputs from making hashing expensive.
    password: str = Field(min_length=8, max_length=128)


class UserOut(_Body):
    id: uuid.UUID
    email: str


class TokenOut(_Body):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int = Field(description="Seconds until the token expires")

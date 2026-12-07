from datetime import datetime
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Registration(Input):
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{3,64}$")
    password: SecretStr

    @field_validator("password")
    @classmethod
    def password_length(cls, value):
        if not 12 <= len(value.get_secret_value()) <= 128:
            raise ValueError("Expected 12 to 128 characters")
        return value


class View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class UserView(View):
    id: UUID
    username: str


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class FileView(View):
    id: UUID
    owner_id: UUID
    filename: str
    original_size: int
    status: str
    created_at: datetime

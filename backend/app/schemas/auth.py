"""Auth request and response bodies."""

from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class RegisterBody(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=8, max_length=72)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        email = value.strip().lower()
        local, separator, domain = email.partition("@")
        if separator != "@" or not local or "." not in domain or " " in email:
            raise ValueError("邮箱格式不正确")
        return email

    @field_validator("password")
    @classmethod
    def password_strength(cls, value: str) -> str:
        if not any(character.isalpha() for character in value):
            raise ValueError("密码需要同时包含字母和数字")
        if not any(character.isdigit() for character in value):
            raise ValueError("密码需要同时包含字母和数字")
        return value


class LoginBody(BaseModel):
    email: str
    password: str

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.strip().lower()


class UserPublic(BaseModel):
    id: int
    email: str
    display_name: str
    created_at: datetime

    model_config = {"from_attributes": True}


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"

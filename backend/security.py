import hashlib
import secrets
from typing import Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from pydantic import BaseModel, ConfigDict, EmailStr, Field, SecretStr, field_validator

hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_urlsafe(32))


def verify(encoded, password):
    try:
        return hasher.verify(encoded, password.get_secret_value())
    except VerifyMismatchError:
        return False


def token_hash(token):
    return hashlib.sha256(token.encode()).hexdigest()


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Login(Input):
    email: EmailStr
    password: SecretStr = Field(min_length=1, max_length=256)


class Access(Input):
    role: Literal["Executive", "Manager", "Admin"]
    active: bool = True
    commercial_owner: bool = False

    @field_validator("commercial_owner")
    @classmethod
    def eligible(cls, value, info):
        if value and (
            info.data.get("role") != "Manager" or not info.data.get("active")
        ):
            raise ValueError("Only active managers can own the pipeline")
        return value


class NewUser(Login, Access):
    password: SecretStr = Field(min_length=12, max_length=256)
    name: str = Field(min_length=1, max_length=100, pattern=r"\S")


class Password(Input):
    current: SecretStr = Field(min_length=1, max_length=256)
    password: SecretStr = Field(min_length=12, max_length=256)

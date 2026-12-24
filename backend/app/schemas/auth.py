from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from app.models.app_user import UserRole


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=200)


class ChangePasswordRequest(BaseModel):
    # How long a new password has to be is checked in the route, so that the
    # answer is in words the page can show.
    current_password: str = Field(min_length=1, max_length=200)
    new_password: str = Field(min_length=1, max_length=200)


class CurrentUser(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    display_name: str
    role: UserRole

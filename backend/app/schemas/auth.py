from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class Credentials(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    created_at: datetime


class AuthResult(BaseModel):
    user: UserOut
    is_new: bool = Field(description="True if this request created the account")
    onboarding_complete: bool

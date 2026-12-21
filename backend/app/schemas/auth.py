from pydantic import BaseModel, EmailStr, Field


class RegisterIn(BaseModel):
    email: EmailStr
    # 12 characters is the floor; the spec asks for secure hashing, not a policy essay.
    password: str = Field(min_length=12, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class ResetRequestIn(BaseModel):
    email: EmailStr


class ResetConfirmIn(BaseModel):
    token: str = Field(min_length=16)
    password: str = Field(min_length=12, max_length=128)


class UserOut(BaseModel):
    id: str
    email: str
    role: str
    is_active: bool

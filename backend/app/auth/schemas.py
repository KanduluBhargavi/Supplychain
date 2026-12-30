from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=1024)


class AuthenticatedUser(BaseModel):
    id: int
    store_id: int
    role: str


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: AuthenticatedUser


class CurrentUserResponse(AuthenticatedUser):
    model_config = ConfigDict(from_attributes=True)

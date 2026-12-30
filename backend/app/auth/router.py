from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import get_current_user
from app.auth.schemas import AuthenticatedUser, LoginRequest, LoginResponse
from app.auth.security import create_access_token, verify_password
from app.database import get_db
from app.models import User

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    email = payload.email.strip().casefold()
    users = db.scalars(
        select(User).where(func.lower(User.email) == email, User.is_active.is_(True))
    ).all()
    matching_users = [user for user in users if verify_password(payload.password, user.password_hash)]

    # Email is unique within a store, so a duplicated email across stores must
    # authenticate to exactly one account before a token can be issued.
    if len(matching_users) != 1:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    user = matching_users[0]
    token, expires_in = create_access_token(user.id)
    return LoginResponse(
        access_token=token,
        expires_in=expires_in,
        user=AuthenticatedUser(id=user.id, store_id=user.store_id, role=user.role),
    )


@router.get("/me", response_model=AuthenticatedUser)
def read_current_user(user: User = Depends(get_current_user)) -> AuthenticatedUser:
    return AuthenticatedUser(id=user.id, store_id=user.store_id, role=user.role)

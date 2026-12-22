from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from database import get_db
from models import User
from schemas import TokenResponse, UserLogin, UserRegister, UserResponse
from utils.auth import create_access_token, get_current_user, hash_password, verify_password
from utils.rate_limit import limit_auth_attempts

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _find_by_email(db: Session, email: str) -> User | None:
    # Case-insensitive: "Ana@Mail.com" and "ana@mail.com" are one mailbox, so one account.
    return db.query(User).filter(func.lower(User.email) == email.lower()).first()


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(limit_auth_attempts)],
)
def register(user_data: UserRegister, db: Session = Depends(get_db)):
    if _find_by_email(db, user_data.email):
        raise HTTPException(status_code=400, detail="Email is already registered")

    new_user = User(name=user_data.name, email=user_data.email.lower(), password_hash=hash_password(user_data.password))
    db.add(new_user)
    try:
        db.commit()
    except IntegrityError as e:  # a concurrent registration for the same address won the race
        db.rollback()
        raise HTTPException(status_code=400, detail="Email is already registered") from e
    db.refresh(new_user)
    return new_user


@router.post("/login", response_model=TokenResponse, dependencies=[Depends(limit_auth_attempts)])
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    user = _find_by_email(db, credentials.email)
    if not user or not verify_password(credentials.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password")

    token = create_access_token(user_id=user.id)
    return TokenResponse(access_token=token, token_type="bearer", user_name=user.name, user_email=user.email)


@router.get("/me", response_model=UserResponse)
def get_me(current_user: User = Depends(get_current_user)):
    return current_user

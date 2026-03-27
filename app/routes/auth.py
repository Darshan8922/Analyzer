from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from app.core.deps import get_db
from app.models.user import User
from app.core.auth import get_current_user
from app.core.security import hash_password, verify_password, create_token
from pydantic import BaseModel, EmailStr, constr
import os

router = APIRouter()

class SignupIn(BaseModel):
    email: EmailStr
    password: constr(min_length=8)

class LoginIn(BaseModel):
    email: EmailStr
    password: constr(min_length=8)


ADMIN_EMAILS = {
    email.strip().lower()
    for email in os.environ.get("ADMIN_EMAILS", "").split(",")
    if email.strip()
}


@router.post("/signup")
def signup(user: SignupIn, db: Session = Depends(get_db)):
                        
    existing = db.query(User).filter(User.email == user.email).first()
    if existing:
        raise HTTPException(status_code=400, detail="User already registered")

    role = "admin" if user.email.lower() in ADMIN_EMAILS else "user"
    new_user = User(email=user.email, password=hash_password(user.password), role=role)
    db.add(new_user)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=400, detail="User already registered")

    return {"message": "User registered"}


@router.post("/login")
def login(credentials: LoginIn, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not verify_password(credentials.password, user.password):
        raise HTTPException(status_code=401, detail="Invalid credentials")

    token = create_token({"sub": user.email, "role": user.role})
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return {"email": user.email, "role": user.role}

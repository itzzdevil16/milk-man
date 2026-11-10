"""
Authentication API Router
=========================
Admin login, session verification, and password management.
"""

from fastapi import APIRouter, HTTPException, Depends, status
from backend.database import get_db
from backend.auth import hash_password, verify_password, create_access_token, get_current_admin
from backend.schemas import LoginRequest, TokenResponse, ChangePasswordRequest
from datetime import datetime, timezone

router = APIRouter(prefix="/api/auth", tags=["Authentication"])

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest):
    """Authenticates admin and returns a signed JWT token."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT id, username, password_hash, salt, role FROM admin_users WHERE username = %s;",
                (payload.username,)
            )
            user = cur.fetchone()
            if not user or not verify_password(payload.password, user["password_hash"], user["salt"]):
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="Invalid username or password"
                )

            # Update last login
            cur.execute("UPDATE admin_users SET last_login = NOW() WHERE id = %s;", (user["id"],))
            conn.commit()

            token = create_access_token({"sub": user["username"], "role": user["role"]})
            return {
                "access_token": token,
                "token_type": "bearer",
                "username": user["username"],
                "role": user["role"]
            }

@router.get("/me")
def get_current_user_info(current_user: dict = Depends(get_current_admin)):
    """Returns the authenticated user profile."""
    return {"status": "authenticated", "user": current_user}

@router.post("/change-password")
def change_password(payload: ChangePasswordRequest, current_user: dict = Depends(get_current_admin)):
    """Allows authenticated admin to change password."""
    username = current_user["username"]
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, password_hash, salt FROM admin_users WHERE username = %s;", (username,))
            user = cur.fetchone()
            if not user or not verify_password(payload.old_password, user["password_hash"], user["salt"]):
                raise HTTPException(status_code=400, detail="Current password incorrect")

            new_hash, new_salt = hash_password(payload.new_password)
            cur.execute(
                "UPDATE admin_users SET password_hash = %s, salt = %s WHERE id = %s;",
                (new_hash, new_salt, user["id"])
            )
            conn.commit()
            return {"status": "success", "message": "Password changed successfully"}

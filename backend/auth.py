"""
Authentication & Security Module
================================
Password hashing (PBKDF2-HMAC-SHA256 with cryptographic salt),
JWT token generation & verification, and FastAPI security dependencies.
"""

import os
import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Optional
import jwt
from fastapi import HTTPException, Security, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from backend.config import JWT_SECRET_KEY, JWT_ALGORITHM, ACCESS_TOKEN_EXPIRE_MINUTES
from backend.database import get_db

security = HTTPBearer(auto_error=False)

def hash_password(password: str, salt: Optional[str] = None) -> tuple[str, str]:
    """Hashes a password with a cryptographic salt using PBKDF2-HMAC-SHA256."""
    if not salt:
        salt = os.urandom(16).hex()
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000
    ).hex()
    return pwd_hash, salt

def verify_password(plain_password: str, password_hash: str, salt: str) -> bool:
    """Verifies a plain password against the stored hash and salt."""
    expected_hash, _ = hash_password(plain_password, salt)
    return hmac.compare_digest(expected_hash, password_hash)

def create_access_token(data: dict, expires_delta: Optional[timedelta] = None) -> str:
    """Creates a signed JWT access token."""
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)

def decode_access_token(token: str) -> Optional[dict]:
    """Decodes and validates a JWT access token."""
    try:
        payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        return payload
    except jwt.PyJWTError:
        return None

def init_default_admin():
    """Ensures at least one admin user exists in admin_users table."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT count(*) as count FROM admin_users;")
            res = cur.fetchone()
            if res and res["count"] == 0:
                pwd_hash, salt = hash_password("1234")
                cur.execute(
                    "INSERT INTO admin_users (username, password_hash, salt, role) VALUES (%s, %s, %s, %s);",
                    ("admin", pwd_hash, salt, "admin")
                )
                conn.commit()

async def get_current_admin(credentials: Optional[HTTPAuthorizationCredentials] = Security(security)):
    """FastAPI dependency to authenticate admin requests."""
    # Check if auth is enabled in system settings
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT auth_enabled FROM system_settings WHERE id = 'global';")
            cfg = cur.fetchone()
            if cfg and not cfg.get("auth_enabled", True):
                return {"username": "admin", "role": "admin"}

    if not credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    if not payload or "sub" not in payload:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT id, username, role FROM admin_users WHERE username = %s;", (payload["sub"],))
            user = cur.fetchone()
            if not user:
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="User account no longer exists."
                )
            return user

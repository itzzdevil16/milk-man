"""
Configuration & Environment Settings
====================================
Loads settings from .env file or system environment.
"""

import os
from dotenv import load_dotenv

# Load .env file from project root
dotenv_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".env"))
load_dotenv(dotenv_path)

DB_HOST = os.getenv("PG_HOST", "localhost")
DB_PORT = int(os.getenv("PG_PORT", "5433"))
DB_USER = os.getenv("PG_USER", "postgres")
DB_PASSWORD = os.getenv("PG_PASSWORD", "")
DB_NAME = os.getenv("DB_NAME", "milk_distributor_db")

APP_ENV = os.getenv("APP_ENV", "development")
API_PORT = int(os.getenv("API_PORT", "8000"))
API_HOST = os.getenv("API_HOST", "0.0.0.0")

# CORS Origins
raw_cors = os.getenv("CORS_ORIGINS", "*")
if raw_cors == "*":
    CORS_ORIGINS = ["*"]
else:
    CORS_ORIGINS = [origin.strip() for origin in raw_cors.split(",") if origin.strip()]

# JWT & Authentication
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "nikhil_milk_erp_jwt_secret_key_2026_dev")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
ACCESS_TOKEN_EXPIRE_MINUTES = int(os.getenv("ACCESS_TOKEN_EXPIRE_MINUTES", "1440"))

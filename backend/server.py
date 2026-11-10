"""
Nikhil Milk Dairy ERP - Complete FastAPI Production Backend
===========================================================
Fully PostgreSQL-driven, RESTful, authenticated backend service.
"""

import os
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
import uvicorn

from backend.config import CORS_ORIGINS, API_PORT, API_HOST, DB_NAME
from backend.database import get_db, close_pool
from backend.auth import init_default_admin
from backend.routers import (
    auth, products, retailers, orders, register,
    crates, bills, payments, settings, backup, migration
)

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup: ensure default admin exists
    try:
        init_default_admin()
        print(">> Database connected and admin credentials initialized.")
    except Exception as e:
        print(f"Warning on startup initialization: {e}")
    yield
    # Shutdown: cleanly close database pool
    close_pool()
    print(">> Database connection pool closed.")

app = FastAPI(
    title="Nikhil Milk Dairy ERP Backend",
    description="Production PostgreSQL-driven backend for route-based dairy distribution ERP.",
    version="3.0.0",
    lifespan=lifespan
)

# CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include All Modular Routers
app.include_router(auth.router)
app.include_router(products.router)
app.include_router(retailers.router)
app.include_router(orders.router)
app.include_router(register.router)
app.include_router(crates.router)
app.include_router(bills.router)
app.include_router(payments.router)
app.include_router(settings.router)
app.include_router(backup.router)
app.include_router(migration.router)

# Health Check Endpoint
@app.get("/api/health")
def health_check():
    """Checks PostgreSQL connectivity and reports table metrics."""
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT count(*) as count FROM retailers;")
                ret_count = cur.fetchone()["count"]
                cur.execute("SELECT count(*) as count FROM products;")
                prod_count = cur.fetchone()["count"]
                cur.execute("SELECT count(*) as count FROM daily_register;")
                reg_count = cur.fetchone()["count"]
        return {
            "status": "connected",
            "database": DB_NAME,
            "metrics": {
                "retailers": ret_count,
                "products": prod_count,
                "register_entries": reg_count
            }
        }
    except Exception as e:
        return {"status": "error", "error": "Database connection error"}

# Legacy Compatible Sync Endpoint
@app.post("/api/sync")
async def legacy_sync(req: Request):
    """Backward compatibility wrapper redirecting to full migration/sync engine."""
    data = await req.json()
    if not data:
        raise HTTPException(status_code=400, detail="Empty data")
    return migration.migrate_localstorage_data(data, dry_run=False, current_user={"username": "sync_client"})

# Mount Frontend static files
FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("backend.server:app", host=API_HOST, port=API_PORT, reload=False)

"""
Nikhil Milk Dairy ERP - Complete FastAPI Production Backend
===========================================================
Fully PostgreSQL-driven, RESTful, authenticated backend service.
"""

import os
import json
import socket
import time
import threading
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from typing import Optional
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import JSONResponse
import uvicorn

from backend.config import CORS_ORIGINS, API_PORT, API_HOST, DB_NAME, DB_HOST, DB_PORT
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

# Multi-Device Full-State Sync Endpoints
_sync_lock = threading.Lock()
_pg_retry_after = 0.0
SYNC_STATE_FILE = os.path.abspath(os.path.join(os.path.dirname(__file__), "erp_shared_state.json"))

def _is_pg_reachable() -> bool:
    global _pg_retry_after
    now = time.monotonic()
    if now < _pg_retry_after:
        return False
    try:
        with socket.create_connection((DB_HOST, DB_PORT), timeout=0.25):
            return True
    except Exception:
        _pg_retry_after = now + 15.0
        return False

def _read_file_sync_state():
    if not os.path.exists(SYNC_STATE_FILE):
        return None
    try:
        with open(SYNC_STATE_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and isinstance(data.get("state"), dict):
            return data
    except Exception:
        pass
    return None

def _write_file_sync_state(version: int, updated_at: str, state: dict):
    tmp_path = SYNC_STATE_FILE + ".tmp"
    payload = {"version": version, "updated_at": updated_at, "state": state}
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)
    os.replace(tmp_path, SYNC_STATE_FILE)

def _read_pg_sync_state():
    if not _is_pg_reachable():
        return None
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS erp_shared_state (
                        id TEXT PRIMARY KEY DEFAULT 'global',
                        version BIGINT NOT NULL DEFAULT 1,
                        state_json JSONB NOT NULL,
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                """)
                conn.commit()
                cur.execute("SELECT version, state_json, updated_at FROM erp_shared_state WHERE id = 'global';")
                row = cur.fetchone()
                if row and isinstance(row.get("state_json"), dict):
                    upd = row["updated_at"].isoformat() if row.get("updated_at") else None
                    return {"version": int(row["version"]), "updated_at": upd, "state": row["state_json"]}
    except Exception:
        pass
    return None

def _write_pg_sync_state(version: int, state: dict) -> bool:
    if not _is_pg_reachable():
        return False
    try:
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS erp_shared_state (
                        id TEXT PRIMARY KEY DEFAULT 'global',
                        version BIGINT NOT NULL DEFAULT 1,
                        state_json JSONB NOT NULL,
                        updated_at TIMESTAMPTZ DEFAULT NOW()
                    );
                """)
                cur.execute("""
                    INSERT INTO erp_shared_state (id, version, state_json, updated_at)
                    VALUES ('global', %s, %s::jsonb, NOW())
                    ON CONFLICT (id) DO UPDATE SET
                        version = EXCLUDED.version,
                        state_json = EXCLUDED.state_json,
                        updated_at = NOW();
                """, (version, json.dumps(state, ensure_ascii=False)))
                conn.commit()
                return True
    except Exception:
        return False

@app.get("/api/sync/state")
def get_sync_state(since_version: Optional[int] = None):
    """Returns latest shared ERP state across devices (PostgreSQL with file fallback)."""
    with _sync_lock:
        pg_rec = _read_pg_sync_state()
        file_rec = _read_file_sync_state()
        rec = None
        if pg_rec and file_rec:
            rec = pg_rec if pg_rec["version"] >= file_rec["version"] else file_rec
        else:
            rec = pg_rec or file_rec

        if not rec:
            return {"has_state": False, "version": 0, "changed": False, "state": None}

        ver = int(rec.get("version") or 1)
        if since_version is not None and since_version == ver:
            return {"has_state": True, "version": ver, "changed": False}

        return {
            "has_state": True,
            "version": ver,
            "changed": True,
            "updated_at": rec.get("updated_at"),
            "state": rec["state"]
        }

@app.post("/api/sync/state")
async def save_sync_state(req: Request):
    """Stores latest shared ERP state so all devices see the same stored data."""
    body = await req.json()
    if not isinstance(body, dict):
        raise HTTPException(status_code=400, detail="Invalid payload")
    state = body.get("state") if "state" in body else body
    if not isinstance(state, dict) or "prod" not in state or "ret" not in state:
        raise HTTPException(status_code=400, detail="Invalid ERP state payload")

    with _sync_lock:
        pg_rec = _read_pg_sync_state()
        file_rec = _read_file_sync_state()
        cur_ver = max(
            int(pg_rec["version"]) if pg_rec else 0,
            int(file_rec["version"]) if file_rec else 0
        )
        new_ver = cur_ver + 1
        now_iso = datetime.now(timezone.utc).isoformat()
        _write_file_sync_state(new_ver, now_iso, state)
        pg_ok = _write_pg_sync_state(new_ver, state)
        return {
            "ok": True,
            "version": new_ver,
            "updated_at": now_iso,
            "storage": "postgresql+file" if pg_ok else "file"
        }

# Mount Frontend static files
FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="static")

if __name__ == "__main__":
    uvicorn.run("backend.server:app", host=API_HOST, port=API_PORT, reload=False)

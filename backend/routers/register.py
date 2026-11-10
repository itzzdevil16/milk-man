"""
Daily Register API Router
=========================
Core delivery register grid, pouch quantity updates, rate freezing, and day finalization.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from datetime import date
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import RegisterCellUpdate, RegisterBatchUpdate, LockRegisterRequest, ReopenRegisterRequest

router = APIRouter(prefix="/api/register", tags=["Daily Register"])

@router.get("/{register_date}")
def get_daily_register(register_date: str):
    """Retrieves full register matrix for a given date."""
    with get_db() as conn:
        with conn.cursor() as cur:
            # Check if finalized
            cur.execute("SELECT * FROM finalized_dates WHERE register_date = %s;", (register_date,))
            fin = cur.fetchone()
            is_finalized = bool(fin and fin["is_finalized"])

            # Fetch all register entries
            cur.execute("""
                SELECT dr.retailer_id, dr.product_id, dr.ordered_pouches, dr.is_zero_confirmed, dr.locked
                FROM daily_register dr
                WHERE dr.register_date = %s;
            """, (register_date,))
            entries = cur.fetchall()

            # Transform into grid: { [retailer_id]: { [product_id]: pouches } }
            grid = {}
            for row in entries:
                rid = row["retailer_id"]
                pid = row["product_id"]
                if rid not in grid:
                    grid[rid] = {}
                grid[rid][pid] = row["ordered_pouches"]

            return {
                "register_date": register_date,
                "is_finalized": is_finalized,
                "finalized_at": fin["finalized_at"].isoformat() if fin and fin.get("finalized_at") else None,
                "grid": grid,
                "raw_entries": entries
            }

@router.post("/cell")
def update_register_cell(payload: RegisterCellUpdate, current_user: dict = Depends(get_current_admin)):
    """Updates or sets ordered pouches for a retailer and product on a given date."""
    with get_db() as conn:
        with conn.cursor() as cur:
            # Check if date is locked
            cur.execute("SELECT is_finalized FROM finalized_dates WHERE register_date = %s;", (payload.register_date,))
            fin = cur.fetchone()
            if fin and fin["is_finalized"]:
                raise HTTPException(status_code=400, detail="Cannot edit quantities on a finalized/locked date. Reopen day first.")

            pouches = int(payload.ordered_pouches or 0)
            cur.execute("""
                INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (register_date, retailer_id, product_id)
                DO UPDATE SET ordered_pouches = EXCLUDED.ordered_pouches,
                              is_zero_confirmed = EXCLUDED.is_zero_confirmed,
                              updated_at = NOW()
                RETURNING *;
            """, (payload.register_date, payload.retailer_id, payload.product_id, pouches, payload.is_zero_confirmed))
            saved = cur.fetchone()
            conn.commit()
            return {"status": "saved", "entry": saved}

@router.post("/batch")
def update_register_batch(payload: RegisterBatchUpdate, current_user: dict = Depends(get_current_admin)):
    """Batch updates multiple cells in the daily register."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT is_finalized FROM finalized_dates WHERE register_date = %s;", (payload.register_date,))
            fin = cur.fetchone()
            if fin and fin["is_finalized"]:
                raise HTTPException(status_code=400, detail="Cannot edit quantities on a finalized/locked date.")

            for entry in payload.entries:
                pouches = int(entry.ordered_pouches or 0)
                cur.execute("""
                    INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed)
                    VALUES (%s, %s, %s, %s, %s)
                    ON CONFLICT (register_date, retailer_id, product_id)
                    DO UPDATE SET ordered_pouches = EXCLUDED.ordered_pouches,
                                  is_zero_confirmed = EXCLUDED.is_zero_confirmed,
                                  updated_at = NOW();
                """, (payload.register_date, entry.retailer_id, entry.product_id, pouches, entry.is_zero_confirmed))
            conn.commit()
            return {"status": "batch_saved", "count": len(payload.entries)}

@router.post("/finalize")
def finalize_register_day(payload: LockRegisterRequest, current_user: dict = Depends(get_current_admin)):
    """Freezes daily rates and locks the register for that day."""
    with get_db() as conn:
        with conn.cursor() as cur:
            # 1. Take rate snapshot for all products
            cur.execute("SELECT id, rate FROM products WHERE is_active = true;")
            products = cur.fetchall()
            for p in products:
                cur.execute("""
                    INSERT INTO daily_rate_snapshots (register_date, product_id, rate)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (register_date, product_id) DO UPDATE SET rate = EXCLUDED.rate;
                """, (payload.register_date, p["id"], p["rate"]))

            # 2. Lock all entries for that date
            cur.execute("UPDATE daily_register SET locked = true WHERE register_date = %s;", (payload.register_date,))

            # 3. Insert or update finalized_dates
            cur.execute("""
                INSERT INTO finalized_dates (register_date, finalized_by, is_finalized, finalized_at)
                VALUES (%s, %s, true, NOW())
                ON CONFLICT (register_date) DO UPDATE SET is_finalized = true, finalized_at = NOW(), finalized_by = EXCLUDED.finalized_by;
            """, (payload.register_date, payload.finalized_by or "admin"))

            # 4. Audit log
            cur.execute("""
                INSERT INTO audit_logs (action, performed_by, details)
                VALUES ('FINALIZE_DAY', %s, %s);
            """, (payload.finalized_by or "admin", f'{{"date": "{payload.register_date}"}}'))

            conn.commit()
            return {"status": "finalized", "register_date": payload.register_date}

@router.post("/reopen")
def reopen_register_day(payload: ReopenRegisterRequest, current_user: dict = Depends(get_current_admin)):
    """Reopens a finalized day with an audit reason."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE finalized_dates SET is_finalized = false WHERE register_date = %s;", (payload.register_date,))
            cur.execute("UPDATE daily_register SET locked = false WHERE register_date = %s;", (payload.register_date,))

            cur.execute("""
                INSERT INTO audit_logs (action, performed_by, details)
                VALUES ('REOPEN_DAY', %s, %s);
            """, (current_user.get("username", "admin"), f'{{"date": "{payload.register_date}", "reason": "{payload.reason}"}}'))

            conn.commit()
            return {"status": "reopened", "register_date": payload.register_date}

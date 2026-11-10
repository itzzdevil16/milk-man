"""
Crate Management API Router
===========================
Tracking crate movements (issues, returns, loose pouches) and brand balances.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import CrateTransactionCreate
from backend.services import get_retailer_crate_balance

router = APIRouter(prefix="/api/crates", tags=["Crate Management"])

@router.get("/transactions")
def list_crate_transactions(record_date: Optional[str] = None, retailer_id: Optional[str] = None, brand: Optional[str] = None):
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT * FROM crate_transactions WHERE is_void = false"
            params = []
            if record_date:
                sql += " AND record_date = %s"
                params.append(record_date)
            if retailer_id:
                sql += " AND retailer_id = %s"
                params.append(retailer_id)
            if brand:
                sql += " AND brand = %s"
                params.append(brand)
            sql += " ORDER BY record_date DESC, id DESC;"
            cur.execute(sql, params)
            return cur.fetchall()

@router.post("/transactions")
def record_crate_movement(payload: CrateTransactionCreate, current_user: dict = Depends(get_current_admin)):
    """Records an issue or return of crates."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO crate_transactions (record_date, retailer_id, brand, issued_crates, returned_crates, loose_pouches, capacity, source, note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
            """, (
                payload.record_date, payload.retailer_id, payload.brand,
                payload.issued_crates, payload.returned_crates, payload.loose_pouches,
                payload.capacity, payload.source, payload.note
            ))
            tx = cur.fetchone()
            conn.commit()
            return {"status": "recorded", "transaction": tx}

@router.post("/transactions/{transaction_id}/void")
def void_crate_transaction(transaction_id: int, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE crate_transactions SET is_void = true WHERE id = %s RETURNING id;", (transaction_id,))
            voided = cur.fetchone()
            if not voided:
                raise HTTPException(status_code=404, detail="Transaction not found")
            conn.commit()
            return {"status": "voided", "id": transaction_id}

@router.get("/balance/{retailer_id}")
def get_balance(retailer_id: str, date_str: Optional[str] = None):
    with get_db() as conn:
        stats = get_retailer_crate_balance(conn, retailer_id, date_str or "9999-12-31")
        return {"retailer_id": retailer_id, **stats}

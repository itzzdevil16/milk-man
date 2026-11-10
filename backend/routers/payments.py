"""
Payments & Collections API Router
=================================
Collection entries (Cash, UPI, Bank Transfer, Cheque), receipts, and non-destructive voiding.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from datetime import datetime
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import PaymentCreate, PaymentVoidRequest

router = APIRouter(prefix="/api/payments", tags=["Payments & Collections"])

@router.get("")
def list_payments(payment_date: Optional[str] = None, retailer_id: Optional[str] = None, status: Optional[str] = None):
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT * FROM payments WHERE 1=1"
            params = []
            if payment_date:
                sql += " AND payment_date = %s"
                params.append(payment_date)
            if retailer_id:
                sql += " AND retailer_id = %s"
                params.append(retailer_id)
            if status:
                sql += " AND status = %s"
                params.append(status)
            sql += " ORDER BY payment_date DESC, id DESC;"
            cur.execute(sql, params)
            return cur.fetchall()

@router.post("")
def record_payment(payload: PaymentCreate, current_user: dict = Depends(get_current_admin)):
    """Records a new collection payment with unique receipt number and duplicate check."""
    receipt_no = f"RCP-{int(datetime.now().timestamp() * 1000)}"

    with get_db() as conn:
        with conn.cursor() as cur:
            # Duplicate check: check if identical payment was recorded for this retailer within last 5 minutes
            cur.execute("""
                SELECT id FROM payments
                WHERE retailer_id = %s AND payment_date = %s AND amount = %s AND payment_mode = %s
                  AND created_at >= (NOW() - INTERVAL '3 minutes') AND status = 'Confirmed';
            """, (payload.retailer_id, payload.payment_date, payload.amount, payload.payment_mode))
            dup = cur.fetchone()
            if dup:
                raise HTTPException(status_code=400, detail="Potential duplicate payment detected within the last 3 minutes.")

            cur.execute("""
                INSERT INTO payments (receipt_no, payment_date, retailer_id, amount, payment_mode, upi_ref, status, allocation, notes)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING *;
            """, (
                receipt_no, payload.payment_date, payload.retailer_id, payload.amount,
                payload.payment_mode, payload.upi_ref, payload.status, payload.allocation, payload.notes
            ))
            pay = cur.fetchone()
            conn.commit()
            return {"status": "recorded", "payment": pay}

@router.post("/{payment_id}/void")
def void_payment(payment_id: int, payload: PaymentVoidRequest, current_user: dict = Depends(get_current_admin)):
    """Voids a payment without deleting historical records."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM payments WHERE id = %s;", (payment_id,))
            pay = cur.fetchone()
            if not pay:
                raise HTTPException(status_code=404, detail="Payment record not found")
            if pay["status"] == "Voided":
                raise HTTPException(status_code=400, detail="Payment is already voided")

            cur.execute("""
                UPDATE payments
                SET status = 'Voided', void_reason = %s
                WHERE id = %s
                RETURNING *;
            """, (payload.void_reason, payment_id))
            voided = cur.fetchone()

            # Record in audit log
            cur.execute("""
                INSERT INTO audit_logs (action, performed_by, details)
                VALUES ('VOID_PAYMENT', %s, %s);
            """, (current_user.get("username", "admin"), f'{{"payment_id": {payment_id}, "reason": "{payload.void_reason}"}}'))

            conn.commit()
            return {"status": "voided", "payment": voided}

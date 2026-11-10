"""
Daily Bills & Invoicing API Router
==================================
Calculation, generation, and storage of daily delivery bills and invoices.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from datetime import date, datetime
import json
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import BillGenerateRequest
from backend.services import calculate_billed_for_date, calculate_retailer_outstanding, round_inr

router = APIRouter(prefix="/api/bills", tags=["Daily Bills"])

@router.get("")
def list_bills(bill_date: Optional[str] = None, retailer_id: Optional[str] = None):
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT * FROM daily_bills WHERE 1=1"
            params = []
            if bill_date:
                sql += " AND bill_date = %s"
                params.append(bill_date)
            if retailer_id:
                sql += " AND retailer_id = %s"
                params.append(retailer_id)
            sql += " ORDER BY bill_date DESC, id DESC;"
            cur.execute(sql, params)
            return cur.fetchall()

@router.get("/{invoice_number}")
def get_bill_by_invoice(invoice_number: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM daily_bills WHERE invoice_number = %s;", (invoice_number,))
            b = cur.fetchone()
            if not b:
                raise HTTPException(status_code=404, detail="Invoice not found")
            return b

@router.post("/generate")
def generate_bill(payload: BillGenerateRequest, current_user: dict = Depends(get_current_admin)):
    """Calculates and upserts daily bill: milk_total, prev_outstanding, today_bill, paid_amount, balance_due."""
    b_date = payload.bill_date
    r_id = payload.retailer_id
    clean_date = b_date.replace("-", "")
    invoice_no = f"INV-{clean_date}-{r_id}"

    with get_db() as conn:
        # 1. Calculate today's delivery total
        billed_info = calculate_billed_for_date(conn, r_id, b_date)
        today_bill = billed_info["total"]
        line_items = billed_info["line_items"]

        # 2. Previous day's date
        with conn.cursor() as cur:
            cur.execute("SELECT (%s::date - INTERVAL '1 day')::date as prev_date;", (b_date,))
            prev_d = str(cur.fetchone()["prev_date"])

        # 3. Previous outstanding
        prev_due = calculate_retailer_outstanding(conn, r_id, prev_d)

        # 4. Paid today
        with conn.cursor() as cur:
            cur.execute("""
                SELECT SUM(amount) as paid_today
                FROM payments
                WHERE retailer_id = %s AND payment_date = %s AND status = 'Confirmed';
            """, (r_id, b_date))
            paid_res = cur.fetchone()
            paid_amount = float(paid_res["paid_today"] or 0.0)

        # 5. Balance due
        balance_due = round_inr(prev_due + today_bill - paid_amount)

        # 6. Upsert into daily_bills
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO daily_bills (invoice_number, bill_date, retailer_id, line_items, milk_total, prev_outstanding, today_bill, paid_amount, balance_due, is_finalized)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, false)
                ON CONFLICT (bill_date, retailer_id) DO UPDATE SET
                    line_items = EXCLUDED.line_items,
                    milk_total = EXCLUDED.milk_total,
                    prev_outstanding = EXCLUDED.prev_outstanding,
                    today_bill = EXCLUDED.today_bill,
                    paid_amount = EXCLUDED.paid_amount,
                    balance_due = EXCLUDED.balance_due
                RETURNING *;
            """, (
                invoice_no, b_date, r_id, json.dumps(line_items),
                today_bill, prev_due, today_bill, paid_amount, balance_due
            ))
            bill = cur.fetchone()
            conn.commit()
            return {"status": "generated", "bill": bill}

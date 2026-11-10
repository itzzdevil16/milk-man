"""
Orders & Intake API Router
==========================
Customer order intake, late order flagging, and posting orders into the daily register.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from datetime import date, datetime
import json
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import OrderCreate, OrderUpdate

router = APIRouter(prefix="/api/orders", tags=["Orders"])

@router.get("")
def list_orders(order_date: Optional[str] = None, retailer_id: Optional[str] = None, status: Optional[str] = None):
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT * FROM orders WHERE 1=1"
            params = []
            if order_date:
                sql += " AND order_date = %s"
                params.append(order_date)
            if retailer_id:
                sql += " AND retailer_id = %s"
                params.append(retailer_id)
            if status:
                sql += " AND status = %s"
                params.append(status)
            sql += " ORDER BY order_date DESC, order_time DESC;"
            cur.execute(sql, params)
            return cur.fetchall()

@router.post("")
def create_order(payload: OrderCreate):
    """Creates a new intake order."""
    order_id = payload.id or f"ORD-{int(datetime.now().timestamp() * 1000)}"
    ord_date = payload.order_date or date.today()
    ord_time = payload.order_time or datetime.now().strftime("%H:%M:%S")

    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO orders (id, retailer_id, order_date, order_time, source, status, items, is_late, posted_to_register, note)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, false, %s)
                RETURNING *;
            """, (
                order_id, payload.retailer_id, ord_date, ord_time,
                payload.source, payload.status, json.dumps(payload.items),
                payload.is_late, payload.note
            ))
            created = cur.fetchone()
            conn.commit()
            return {"status": "created", "order": created}

@router.post("/{order_id}/post-to-register")
def post_order_to_register(order_id: str, current_user: dict = Depends(get_current_admin)):
    """Atomically posts an intake order into daily_register."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM orders WHERE id = %s FOR UPDATE;", (order_id,))
            order = cur.fetchone()
            if not order:
                raise HTTPException(status_code=404, detail="Order not found")
            if order["posted_to_register"]:
                raise HTTPException(status_code=400, detail="Order has already been posted to register")

            reg_date = order["order_date"]
            ret_id = order["retailer_id"]
            items = order["items"] if isinstance(order["items"], dict) else json.loads(order["items"])

            for prod_id, qty in items.items():
                cur.execute("""
                    INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed, locked)
                    VALUES (%s, %s, %s, %s, false, false)
                    ON CONFLICT (register_date, retailer_id, product_id)
                    DO UPDATE SET ordered_pouches = daily_register.ordered_pouches + EXCLUDED.ordered_pouches, updated_at = NOW();
                """, (reg_date, ret_id, prod_id, int(qty)))

            cur.execute("UPDATE orders SET posted_to_register = true, status = 'Posted', updated_at = NOW() WHERE id = %s;", (order_id,))
            conn.commit()
            return {"status": "posted", "order_id": order_id, "register_date": str(reg_date)}

@router.post("/{order_id}/cancel")
def cancel_order(order_id: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE orders SET status = 'Cancelled', updated_at = NOW() WHERE id = %s AND status = 'Pending' RETURNING id;", (order_id,))
            cancelled = cur.fetchone()
            if not cancelled:
                raise HTTPException(status_code=400, detail="Order cannot be cancelled or was not found")
            conn.commit()
            return {"status": "cancelled", "order_id": order_id}

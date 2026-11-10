"""
Retailers & Customers API Router
================================
Management of delivery routes, retailers, credit limits, and balances.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
import json
from datetime import date
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import RetailerCreate, RetailerUpdate
from backend.services import calculate_retailer_outstanding, get_retailer_crate_balance

router = APIRouter(prefix="/api/retailers", tags=["Retailers"])

@router.get("")
def list_retailers(route: Optional[str] = None, active_only: bool = False):
    """Lists retailers with route filtering."""
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT id, name, shop_name, phone, route, address, credit_limit, opening_balance, initial_crates, is_active FROM retailers WHERE 1=1"
            params = []
            if route:
                sql += " AND route = %s"
                params.append(route)
            if active_only:
                sql += " AND is_active = true"
            sql += " ORDER BY id ASC;"
            cur.execute(sql, params)
            return cur.fetchall()

@router.get("/{retailer_id}")
def get_retailer(retailer_id: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM retailers WHERE id = %s;", (retailer_id,))
            ret = cur.fetchone()
            if not ret:
                raise HTTPException(status_code=404, detail="Retailer not found")
            return ret

@router.post("")
def create_retailer(payload: RetailerCreate, current_user: dict = Depends(get_current_admin)):
    """Creates a new retailer record."""
    with get_db() as conn:
        with conn.cursor() as cur:
            initial_crates = payload.initial_crates or {"Gokul": 10, "Chitale": 8, "Amul": 4, "Shivanand": 2}
            cur.execute("""
                INSERT INTO retailers (id, name, shop_name, phone, route, address, credit_limit, opening_balance, initial_crates, is_active)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    name = EXCLUDED.name,
                    shop_name = EXCLUDED.shop_name,
                    phone = EXCLUDED.phone,
                    route = EXCLUDED.route,
                    opening_balance = EXCLUDED.opening_balance,
                    is_active = EXCLUDED.is_active,
                    updated_at = NOW()
                RETURNING *;
            """, (
                payload.id, payload.name, payload.shop_name or payload.name,
                payload.phone, payload.route, payload.address,
                payload.credit_limit, payload.opening_balance,
                json.dumps(initial_crates), payload.is_active
            ))
            created = cur.fetchone()
            conn.commit()
            return {"status": "created", "retailer": created}

@router.put("/{retailer_id}")
def update_retailer(retailer_id: str, payload: RetailerUpdate, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM retailers WHERE id = %s;", (retailer_id,))
            ret = cur.fetchone()
            if not ret:
                raise HTTPException(status_code=404, detail="Retailer not found")

            name = payload.name if payload.name is not None else ret["name"]
            shop_name = payload.shop_name if payload.shop_name is not None else ret["shop_name"]
            phone = payload.phone if payload.phone is not None else ret["phone"]
            route = payload.route if payload.route is not None else ret["route"]
            address = payload.address if payload.address is not None else ret["address"]
            credit_limit = payload.credit_limit if payload.credit_limit is not None else ret["credit_limit"]
            opening_balance = payload.opening_balance if payload.opening_balance is not None else ret["opening_balance"]
            initial_crates = json.dumps(payload.initial_crates) if payload.initial_crates is not None else json.dumps(ret["initial_crates"])
            is_active = payload.is_active if payload.is_active is not None else ret["is_active"]

            cur.execute("""
                UPDATE retailers
                SET name = %s, shop_name = %s, phone = %s, route = %s, address = %s,
                    credit_limit = %s, opening_balance = %s, initial_crates = %s, is_active = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING *;
            """, (name, shop_name, phone, route, address, credit_limit, opening_balance, initial_crates, is_active, retailer_id))
            updated = cur.fetchone()
            conn.commit()
            return {"status": "updated", "retailer": updated}

@router.get("/{retailer_id}/balance")
def get_balance(retailer_id: str, date_str: Optional[str] = None):
    """Calculates exact real-time outstanding balance for retailer up to specified date."""
    d = date_str or date.today().isoformat()
    with get_db() as conn:
        bal = calculate_retailer_outstanding(conn, retailer_id, d)
        return {"retailer_id": retailer_id, "up_to_date": d, "outstanding_balance": bal}

@router.get("/{retailer_id}/crates")
def get_crates(retailer_id: str, date_str: Optional[str] = None):
    """Calculates crate balance (initial, issued, returned, closing) per brand."""
    d = date_str or date.today().isoformat()
    with get_db() as conn:
        stats = get_retailer_crate_balance(conn, retailer_id, d)
        return {"retailer_id": retailer_id, "up_to_date": d, **stats}

@router.delete("/{retailer_id}")
def deactivate_retailer(retailer_id: str, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE retailers SET is_active = false, updated_at = NOW() WHERE id = %s;", (retailer_id,))
            conn.commit()
            return {"status": "deactivated", "retailer_id": retailer_id}

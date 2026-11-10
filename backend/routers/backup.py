"""
Backup & Restore API Router
===========================
Full relational database backup export and safe transactional restore.
"""

from fastapi import APIRouter, HTTPException, Depends
from fastapi.responses import JSONResponse
from datetime import datetime, date, time
from decimal import Decimal
import json
from backend.database import get_db
from backend.auth import get_current_admin

router = APIRouter(prefix="/api/backup", tags=["Backup & Restore"])

def serialize_helper(obj):
    if isinstance(obj, (datetime, date, time)):
        return obj.isoformat()
    if isinstance(obj, Decimal):
        return float(obj)
    return str(obj)

@router.get("/export")
def export_backup():
    """Generates complete JSON backup of the PostgreSQL database."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM system_settings;")
            settings = cur.fetchall()
            cur.execute("SELECT * FROM products ORDER BY display_order ASC, id ASC;")
            products = cur.fetchall()
            cur.execute("SELECT * FROM retailers ORDER BY id ASC;")
            retailers = cur.fetchall()
            cur.execute("SELECT * FROM orders ORDER BY order_date DESC;")
            orders = cur.fetchall()
            cur.execute("SELECT * FROM daily_register ORDER BY register_date DESC;")
            register = cur.fetchall()
            cur.execute("SELECT * FROM daily_rate_snapshots;")
            snapshots = cur.fetchall()
            cur.execute("SELECT * FROM finalized_dates;")
            finalized = cur.fetchall()
            cur.execute("SELECT * FROM crate_transactions ORDER BY record_date DESC;")
            crate_tx = cur.fetchall()
            cur.execute("SELECT * FROM daily_bills ORDER BY bill_date DESC;")
            bills = cur.fetchall()
            cur.execute("SELECT * FROM payments ORDER BY payment_date DESC;")
            payments = cur.fetchall()
            cur.execute("SELECT * FROM audit_logs ORDER BY created_at DESC;")
            audit = cur.fetchall()

    payload = {
        "version": "milk_man_erp_v3_postgresql",
        "exported_at": datetime.now().isoformat(),
        "database": "milk_distributor_db",
        "data": {
            "system_settings": settings,
            "products": products,
            "retailers": retailers,
            "orders": orders,
            "daily_register": register,
            "daily_rate_snapshots": snapshots,
            "finalized_dates": finalized,
            "crate_transactions": crate_tx,
            "daily_bills": bills,
            "payments": payments,
            "audit_logs": audit
        }
    }
    return JSONResponse(content=json.loads(json.dumps(payload, default=serialize_helper)))

@router.post("/restore")
def restore_backup(payload: dict, current_user: dict = Depends(get_current_admin)):
    """Safely restores database data within a single rollback-safe transaction."""
    if not payload or "data" not in payload:
        raise HTTPException(status_code=400, detail="Invalid backup file format.")

    data = payload["data"]
    with get_db() as conn:
        try:
            with conn.cursor() as cur:
                # 1. Restore products
                if "products" in data:
                    for p in data["products"]:
                        cur.execute("""
                            INSERT INTO products (id, brand, name, name_mr, pack_size, rate, pouches_per_crate, is_active, display_order)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                brand = EXCLUDED.brand, name = EXCLUDED.name, name_mr = EXCLUDED.name_mr,
                                rate = EXCLUDED.rate, pouches_per_crate = EXCLUDED.pouches_per_crate,
                                is_active = EXCLUDED.is_active, display_order = EXCLUDED.display_order;
                        """, (p["id"], p["brand"], p["name"], p.get("name_mr", p["name"]),
                              p.get("pack_size", "500ml"), p["rate"], p.get("pouches_per_crate", 12),
                              p.get("is_active", True), p.get("display_order", 0)))

                # 2. Restore retailers
                if "retailers" in data:
                    for r in data["retailers"]:
                        init_c = json.dumps(r.get("initial_crates", {}))
                        cur.execute("""
                            INSERT INTO retailers (id, name, shop_name, phone, route, address, credit_limit, opening_balance, initial_crates, is_active)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                name = EXCLUDED.name, shop_name = EXCLUDED.shop_name, phone = EXCLUDED.phone,
                                route = EXCLUDED.route, opening_balance = EXCLUDED.opening_balance,
                                initial_crates = EXCLUDED.initial_crates, is_active = EXCLUDED.is_active;
                        """, (r["id"], r["name"], r.get("shop_name", r["name"]), r.get("phone"),
                              r.get("route", "Kothrud"), r.get("address"), r.get("credit_limit", 10000.0),
                              r.get("opening_balance", 0.0), init_c, r.get("is_active", True)))

                # 3. Restore daily register
                if "daily_register" in data:
                    for dr in data["daily_register"]:
                        cur.execute("""
                            INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed, locked)
                            VALUES (%s, %s, %s, %s, %s, %s)
                            ON CONFLICT (register_date, retailer_id, product_id) DO UPDATE SET
                                ordered_pouches = EXCLUDED.ordered_pouches, locked = EXCLUDED.locked;
                        """, (dr["register_date"], dr["retailer_id"], dr["product_id"], dr.get("ordered_pouches", 0),
                              dr.get("is_zero_confirmed", False), dr.get("locked", False)))

                # 4. Restore payments
                if "payments" in data:
                    for pay in data["payments"]:
                        cur.execute("""
                            INSERT INTO payments (receipt_no, payment_date, retailer_id, amount, payment_mode, upi_ref, status, notes)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (receipt_no) DO NOTHING;
                        """, (pay["receipt_no"], pay["payment_date"], pay["retailer_id"], pay["amount"],
                              pay.get("payment_mode", "Cash"), pay.get("upi_ref"), pay.get("status", "Confirmed"), pay.get("notes")))

                # 5. Restore crate transactions
                if "crate_transactions" in data:
                    for ctx in data["crate_transactions"]:
                        cur.execute("""
                            INSERT INTO crate_transactions (record_date, retailer_id, brand, issued_crates, returned_crates, loose_pouches, capacity, source, note, is_void)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                        """, (ctx["record_date"], ctx["retailer_id"], ctx.get("brand", "Total"),
                              ctx.get("issued_crates", 0), ctx.get("returned_crates", 0), ctx.get("loose_pouches", 0),
                              ctx.get("capacity", 12), ctx.get("source", "register"), ctx.get("note"), ctx.get("is_void", False)))

            conn.commit()
            return {"status": "success", "message": "Database successfully restored from backup."}
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Restore failed: {str(e)}")

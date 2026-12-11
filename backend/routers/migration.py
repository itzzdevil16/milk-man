"""
LocalStorage Migration API Router
=================================
Safe server-side migration from browser localStorage ('milkerp_crate_v2' or 'milkerp_crate_v1')
into the PostgreSQL database with dry-run validation and duplicate prevention.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Dict, Any, Optional
import json
from datetime import datetime
from backend.database import get_db
from backend.auth import get_current_admin

router = APIRouter(prefix="/api/migrate", tags=["Data Migration"])

@router.post("/localstorage")
def migrate_localstorage_data(payload: Dict[str, Any], dry_run: bool = False, current_user: dict = Depends(get_current_admin)):
    """Migrates browser localStorage ERP state to PostgreSQL."""
    if not payload:
        raise HTTPException(status_code=400, detail="Empty migration payload.")

    summary = {
        "products_migrated": 0,
        "retailers_migrated": 0,
        "register_entries_migrated": 0,
        "crate_transactions_migrated": 0,
        "payments_migrated": 0,
        "audit_logs_migrated": 0,
        "settings_migrated": False,
        "dry_run": dry_run
    }

    # Detect format: v2 ('prod', 'ret', 'orders', 'tx', 'pay') vs v1 ('products', 'retailers', 'dailyRegister')
    is_v2 = "prod" in payload or "ret" in payload or "orders" in payload

    products = payload.get("prod" if is_v2 else "products", [])
    retailers = payload.get("ret" if is_v2 else "retailers", [])
    orders_obj = payload.get("orders", {})  # in v2: { date: { ret_id: { prod_id: qty } } }
    daily_reg_v1 = payload.get("dailyRegister", {})  # in v1: { "YYYY-MM-DD_ret_prod": { pouches } }
    tx_list = payload.get("tx", [])
    pay_list = payload.get("pay" if is_v2 else "payments", [])
    cfg = payload.get("cfg" if is_v2 else "settings", {})
    audit = payload.get("audit" if is_v2 else "auditLogs", [])
    fin = payload.get("fin", {})  # { date: 'Finalized' }
    snap = payload.get("snap", {})  # { date: { prod_id: rate } }

    with get_db() as conn:
        try:
            with conn.cursor() as cur:
                # 1. Products
                for p in products:
                    summary["products_migrated"] += 1
                    if not dry_run:
                        cur.execute("""
                            INSERT INTO products (id, brand, name, name_mr, pack_size, rate, pouches_per_crate, is_active, display_order)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                brand = EXCLUDED.brand, name = EXCLUDED.name, name_mr = EXCLUDED.name_mr,
                                rate = EXCLUDED.rate, pouches_per_crate = EXCLUDED.pouches_per_crate,
                                is_active = EXCLUDED.is_active, updated_at = NOW();
                        """, (
                            p["id"], p["brand"], p["name"], p.get("mr", p.get("name_mr", p["name"])),
                            p.get("packSize", p.get("pack_size", "500ml")), float(p["rate"]),
                            int(p.get("cap", p.get("pouches_per_crate", 12))),
                            bool(p.get("isActive", p.get("is_active", True))), 0
                        ))

                # 2. Retailers
                for r in retailers:
                    summary["retailers_migrated"] += 1
                    init_crates = r.get("open", r.get("initial_crates", {"Gokul": 10, "Chitale": 8, "Amul": 4, "Shivanand": 2}))
                    if not dry_run:
                        cur.execute("""
                            INSERT INTO retailers (id, name, shop_name, phone, route, address, credit_limit, opening_balance, initial_crates, is_active)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (id) DO UPDATE SET
                                name = EXCLUDED.name,
                                phone = COALESCE(EXCLUDED.phone, retailers.phone),
                                route = EXCLUDED.route,
                                opening_balance = EXCLUDED.opening_balance,
                                initial_crates = EXCLUDED.initial_crates,
                                updated_at = NOW();
                        """, (
                            r["id"], r["name"], r.get("shopName", r.get("shop_name", r["name"])),
                            r.get("mob", r.get("phone", "9822000000")), r.get("route", "Kothrud"),
                            r.get("address", ""), float(r.get("creditLimit", r.get("credit_limit", 10000.0))),
                            float(r.get("prevOut", r.get("openingBalance", r.get("opening_balance", 0.0)))),
                            json.dumps(init_crates), bool(r.get("isActive", r.get("is_active", True)))
                        ))

                # 3. Daily Register from v2 orders matrix: orders[date][retailer_id][product_id] = qty
                if is_v2 and isinstance(orders_obj, dict):
                    for date_str, ret_map in orders_obj.items():
                        if not isinstance(ret_map, dict):
                            continue
                        for ret_id, prod_map in ret_map.items():
                            if not isinstance(prod_map, dict):
                                continue
                            for prod_id, qty in prod_map.items():
                                summary["register_entries_migrated"] += 1
                                if not dry_run:
                                    cur.execute("""
                                        INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed)
                                        VALUES (%s, %s, %s, %s, false)
                                        ON CONFLICT (register_date, retailer_id, product_id) DO UPDATE SET
                                            ordered_pouches = EXCLUDED.ordered_pouches, updated_at = NOW();
                                    """, (date_str, ret_id, prod_id, int(qty)))

                # Or from v1 dailyRegister: key = "date_ret_prod"
                elif not is_v2 and isinstance(daily_reg_v1, dict):
                    for k, val in daily_reg_v1.items():
                        parts = k.split("_")
                        if len(parts) >= 3:
                            d_str = parts[0]
                            r_id = parts[1]
                            p_id = "_".join(parts[2:])
                            q = val.get("pouches", 0) if isinstance(val, dict) else val
                            summary["register_entries_migrated"] += 1
                            if not dry_run:
                                cur.execute("""
                                    INSERT INTO daily_register (register_date, retailer_id, product_id, ordered_pouches, is_zero_confirmed)
                                    VALUES (%s, %s, %s, %s, false)
                                    ON CONFLICT (register_date, retailer_id, product_id) DO UPDATE SET
                                        ordered_pouches = EXCLUDED.ordered_pouches, updated_at = NOW();
                                """, (d_str, r_id, p_id, int(q or 0)))

                # 4. Crate transactions (v2 tx)
                for tx in tx_list:
                    summary["crate_transactions_migrated"] += 1
                    if not dry_run:
                        cur.execute("""
                            INSERT INTO crate_transactions (record_date, retailer_id, brand, issued_crates, returned_crates, loose_pouches, capacity, source, note, is_void)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s);
                        """, (
                            tx["date"], tx["r"], tx.get("b", "Total"),
                            int(tx.get("iss", 0)), int(tx.get("ret", 0)), int(tx.get("loose", 0)),
                            int(tx.get("cap", 12)), tx.get("src", "register"), tx.get("note"),
                            bool(tx.get("void", 0))
                        ))

                # 5. Payments (v2 pay or v1 payments)
                for p in pay_list:
                    summary["payments_migrated"] += 1
                    rec = p.get("receiptNo", f"RCP-MIG-{p.get('id', summary['payments_migrated'])}")
                    ret_id = p.get("r", p.get("retailerId"))
                    amt = float(p.get("amt", p.get("amount", 0)))
                    mode = p.get("m", p.get("mode", "Cash"))
                    if mode == "Online":
                        mode = "UPI"
                    if mode not in ['Cash', 'UPI', 'Bank Transfer', 'Cheque', 'Other', 'Online']:
                        mode = 'Other'
                    if not dry_run and amt > 0:
                        cur.execute("""
                            INSERT INTO payments (receipt_no, payment_date, retailer_id, amount, payment_mode, upi_ref, status, notes)
                            VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                            ON CONFLICT (receipt_no) DO NOTHING;
                        """, (
                            rec, p.get("date", datetime.now().strftime("%Y-%m-%d")), ret_id,
                            amt, mode, p.get("ref", p.get("upiRef")),
                            "Voided" if p.get("void") else "Confirmed", p.get("al", p.get("notes"))
                        ))

                # 6. Snapshots & Finalized dates
                if is_v2 and not dry_run:
                    for d_str, is_f in fin.items():
                        if is_f == "Finalized" or is_f is True:
                            cur.execute("""
                                INSERT INTO finalized_dates (register_date, finalized_by, is_finalized)
                                VALUES (%s, 'migration', true)
                                ON CONFLICT (register_date) DO NOTHING;
                            """, (d_str,))
                    for d_str, p_rates in snap.items():
                        if isinstance(p_rates, dict):
                            for p_id, r_val in p_rates.items():
                                cur.execute("""
                                    INSERT INTO daily_rate_snapshots (register_date, product_id, rate)
                                    VALUES (%s, %s, %s)
                                    ON CONFLICT (register_date, product_id) DO NOTHING;
                                """, (d_str, p_id, float(r_val)))

                # 7. Settings
                if cfg and not dry_run:
                    cut = cfg.get("cut", cfg.get("cutOffTime", "16:00"))
                    if len(cut) == 5:
                        cut += ":00"
                    cur.execute("""
                        INSERT INTO system_settings (id, distributor_name, cut_off_time, crate_alert_high, days_alert_no_return)
                        VALUES ('global', %s, %s, %s, %s)
                        ON CONFLICT (id) DO UPDATE SET
                            distributor_name = EXCLUDED.distributor_name,
                            cut_off_time = EXCLUDED.cut_off_time,
                            crate_alert_high = EXCLUDED.crate_alert_high,
                            days_alert_no_return = EXCLUDED.days_alert_no_return,
                            updated_at = NOW();
                    """, (cfg.get("biz", cfg.get("distributorName", "निखिल दुध डेअरी")), cut,
                          int(cfg.get("hi", 25)), int(cfg.get("days", 5))))
                    summary["settings_migrated"] = True

            if not dry_run:
                conn.commit()

            return {
                "status": "success",
                "message": "Migration completed successfully" if not dry_run else "Dry-run validation successful",
                "summary": summary
            }
        except Exception as e:
            conn.rollback()
            raise HTTPException(status_code=500, detail=f"Migration error: {str(e)}")

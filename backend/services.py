"""
Core Business Services & Calculation Engine
===========================================
Mirror of frontend business logic with server-side validation,
floating point accuracy protection, and transaction consistency.
"""

from decimal import Decimal, ROUND_HALF_UP
from typing import Dict, Any, List
from backend.database import get_db

def round_inr(val: float | Decimal) -> float:
    """Rounds monetary value to 2 decimal places to avoid floating point inaccuracies."""
    d = Decimal(str(val))
    return float(d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

def calculate_crate_split(pouches: int, pouches_per_crate: int = 12) -> Dict[str, Any]:
    """Calculates crates and loose pouch split."""
    qty = int(pouches) if pouches else 0
    per_crate = int(pouches_per_crate) if pouches_per_crate and pouches_per_crate > 0 else 12
    crates = qty // per_crate
    loose = qty % per_crate
    return {
        "crates": crates,
        "loose": loose,
        "total_pouches": qty,
        "text_en": f"{crates} crates + {loose} loose" if crates and loose else (f"{crates} crates" if crates else f"{loose} loose"),
        "text_mr": f"{crates} क्रेट + {loose} सुटे" if crates and loose else (f"{crates} क्रेट" if crates else f"{loose} सुटे")
    }

def get_product_rate_on_date(conn, product_id: str, date_str: str) -> float:
    """Gets frozen rate snapshot if date is finalized, otherwise current product rate."""
    with conn.cursor() as cur:
        # Check snapshot first
        cur.execute(
            "SELECT rate FROM daily_rate_snapshots WHERE register_date = %s AND product_id = %s;",
            (date_str, product_id)
        )
        snap = cur.fetchone()
        if snap:
            return float(snap["rate"])
        
        # Fallback to current product rate
        cur.execute("SELECT rate FROM products WHERE id = %s;", (product_id,))
        prod = cur.fetchone()
        return float(prod["rate"]) if prod else 0.0

def calculate_billed_for_date(conn, retailer_id: str, date_str: str) -> Dict[str, Any]:
    """Calculates total billed amount and line items for a retailer on a given date."""
    with conn.cursor() as cur:
        cur.execute("""
            SELECT dr.product_id, dr.ordered_pouches, p.name, p.brand, p.pouches_per_crate, p.rate as current_rate,
                   COALESCE(drs.rate, p.rate) as applicable_rate
            FROM daily_register dr
            JOIN products p ON dr.product_id = p.id
            LEFT JOIN daily_rate_snapshots drs ON drs.register_date = dr.register_date AND drs.product_id = dr.product_id
            WHERE dr.register_date = %s AND dr.retailer_id = %s AND dr.ordered_pouches > 0;
        """, (date_str, retailer_id))
        rows = cur.fetchall()

    line_items = []
    total = 0.0
    for r in rows:
        qty = float(r["ordered_pouches"])
        rate = float(r["applicable_rate"])
        amt = round_inr(qty * rate)
        total += amt
        line_items.append({
            "productId": r["product_id"],
            "name": f"{r['brand']} {r['name']}",
            "qty": qty,
            "rate": rate,
            "pouches_per_crate": r["pouches_per_crate"],
            "amount": amt
        })

    return {
        "line_items": line_items,
        "total": round_inr(total)
    }

def calculate_retailer_outstanding(conn, retailer_id: str, up_to_date: str) -> float:
    """Calculates retailer outstanding: opening_balance + sum(all bills <= up_to_date) - sum(all valid payments <= up_to_date)."""
    with conn.cursor() as cur:
        # 1. Retailer opening balance
        cur.execute("SELECT opening_balance FROM retailers WHERE id = %s;", (retailer_id,))
        ret = cur.fetchone()
        if not ret:
            return 0.0
        balance = float(ret["opening_balance"] or 0.0)

        # 2. Sum of all daily deliveries up to date
        cur.execute("""
            SELECT SUM(dr.ordered_pouches * COALESCE(drs.rate, p.rate)) as total_billed
            FROM daily_register dr
            JOIN products p ON dr.product_id = p.id
            LEFT JOIN daily_rate_snapshots drs ON drs.register_date = dr.register_date AND drs.product_id = dr.product_id
            WHERE dr.retailer_id = %s AND dr.register_date <= %s AND dr.ordered_pouches > 0;
        """, (retailer_id, up_to_date))
        billed_res = cur.fetchone()
        total_billed = float(billed_res["total_billed"] or 0.0)

        # 3. Sum of all confirmed payments up to date
        cur.execute("""
            SELECT SUM(amount) as total_paid
            FROM payments
            WHERE retailer_id = %s AND payment_date <= %s AND status = 'Confirmed';
        """, (retailer_id, up_to_date))
        paid_res = cur.fetchone()
        total_paid = float(paid_res["total_paid"] or 0.0)

    final_balance = round_inr(balance + total_billed - total_paid)
    return final_balance

def get_retailer_crate_balance(conn, retailer_id: str, up_to_date: str) -> Dict[str, Any]:
    """Calculates opening, issued, returned and closing crates for a retailer."""
    with conn.cursor() as cur:
        # Initial crate counts from retailer record
        cur.execute("SELECT initial_crates FROM retailers WHERE id = %s;", (retailer_id,))
        ret = cur.fetchone()
        initial_crates = ret["initial_crates"] if ret and ret.get("initial_crates") else {}

        # Aggregate all transactions up to date
        cur.execute("""
            SELECT brand,
                   SUM(issued_crates) as total_iss,
                   SUM(returned_crates) as total_ret
            FROM crate_transactions
            WHERE retailer_id = %s AND record_date <= %s AND is_void = false
            GROUP BY brand;
        """, (retailer_id, up_to_date))
        tx_rows = cur.fetchall()

    summary = {}
    total_closing = 0
    for brand, initial_val in initial_crates.items():
        summary[brand] = {
            "initial": int(initial_val),
            "issued": 0,
            "returned": 0,
            "closing": int(initial_val)
        }

    for row in tx_rows:
        b = row["brand"]
        iss = int(row["total_iss"] or 0)
        ret_c = int(row["total_ret"] or 0)
        if b not in summary:
            summary[b] = {"initial": 0, "issued": iss, "returned": ret_c, "closing": iss - ret_c}
        else:
            summary[b]["issued"] = iss
            summary[b]["returned"] = ret_c
            summary[b]["closing"] = summary[b]["initial"] + iss - ret_c

    for b, stats in summary.items():
        total_closing += stats["closing"]

    return {
        "brands": summary,
        "total_closing": total_closing,
        "is_alert_high": total_closing >= 25,
        "is_alert_negative": total_closing < 0
    }

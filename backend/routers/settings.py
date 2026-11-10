"""
Settings & Audit Logs API Router
================================
Distributor business profile, cutoff times, UI preferences, and system audit logs.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
import json
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import SettingsUpdate, AuditLogCreate

router = APIRouter(prefix="/api/settings", tags=["Settings & Audit"])

@router.get("")
def get_settings():
    """Retrieves current global system settings."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM system_settings WHERE id = 'global';")
            cfg = cur.fetchone()
            if not cfg:
                # Insert default if not present
                cur.execute("""
                    INSERT INTO system_settings (id, distributor_name)
                    VALUES ('global', 'निखिल दुध डेअरी (Nikhil Milk Dairy Pune)')
                    RETURNING *;
                """)
                cfg = cur.fetchone()
                conn.commit()
            return cfg

@router.put("")
def update_settings(payload: SettingsUpdate, current_user: dict = Depends(get_current_admin)):
    """Updates global system settings."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM system_settings WHERE id = 'global';")
            cfg = cur.fetchone()
            if not cfg:
                raise HTTPException(status_code=404, detail="Settings not found")

            name = payload.distributor_name if payload.distributor_name is not None else cfg["distributor_name"]
            phone = payload.distributor_phone if payload.distributor_phone is not None else cfg["distributor_phone"]
            address = payload.distributor_address if payload.distributor_address is not None else cfg["distributor_address"]
            cut_off = payload.cut_off_time if payload.cut_off_time is not None else str(cfg["cut_off_time"])
            currency = payload.currency_symbol if payload.currency_symbol is not None else cfg["currency_symbol"]
            deposit = payload.default_crate_deposit if payload.default_crate_deposit is not None else cfg["default_crate_deposit"]
            vpa = payload.upi_vpa if payload.upi_vpa is not None else cfg["upi_vpa"]
            payee = payload.upi_payee_name if payload.upi_payee_name is not None else cfg["upi_payee_name"]
            hi = payload.crate_alert_high if payload.crate_alert_high is not None else cfg["crate_alert_high"]
            days = payload.days_alert_no_return if payload.days_alert_no_return is not None else cfg["days_alert_no_return"]
            prefix = payload.invoice_prefix if payload.invoice_prefix is not None else cfg["invoice_prefix"]
            modes = payload.payment_modes if payload.payment_modes is not None else cfg["payment_modes"]
            auto15 = payload.auto15_enabled if payload.auto15_enabled is not None else cfg["auto15_enabled"]
            auth_en = payload.auth_enabled if payload.auth_enabled is not None else cfg["auth_enabled"]

            cur.execute("""
                UPDATE system_settings
                SET distributor_name = %s, distributor_phone = %s, distributor_address = %s,
                    cut_off_time = %s, currency_symbol = %s, default_crate_deposit = %s,
                    upi_vpa = %s, upi_payee_name = %s, crate_alert_high = %s,
                    days_alert_no_return = %s, invoice_prefix = %s, payment_modes = %s,
                    auto15_enabled = %s, auth_enabled = %s, updated_at = NOW()
                WHERE id = 'global'
                RETURNING *;
            """, (name, phone, address, cut_off, currency, deposit, vpa, payee, hi, days, prefix, modes, auto15, auth_en))
            updated = cur.fetchone()
            conn.commit()
            return {"status": "updated", "settings": updated}

@router.get("/audit-logs")
def get_audit_logs(limit: int = 100):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM audit_logs ORDER BY created_at DESC LIMIT %s;", (limit,))
            return cur.fetchall()

@router.post("/audit-logs")
def create_audit_log(payload: AuditLogCreate, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO audit_logs (action, performed_by, details)
                VALUES (%s, %s, %s)
                RETURNING *;
            """, (payload.action, payload.performed_by or current_user.get("username", "Admin"), json.dumps(payload.details)))
            entry = cur.fetchone()
            conn.commit()
            return {"status": "logged", "entry": entry}

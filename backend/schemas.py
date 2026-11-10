"""
Pydantic Request & Response Validation Schemas
==============================================
Ensures robust type validation and sanitization for all ERP modules.
"""

from pydantic import BaseModel, Field
from typing import Optional, Dict, Any, List
from datetime import date, time, datetime

# --- Auth Schemas ---
class LoginRequest(BaseModel):
    username: str = Field(..., min_length=1, max_length=50)
    password: str = Field(..., min_length=1)

class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str = Field(..., min_length=4)

# --- Product Schemas ---
class ProductCreate(BaseModel):
    id: str = Field(..., min_length=1, max_length=50)
    brand: str
    name: str
    name_mr: Optional[str] = None
    pack_size: Optional[str] = "500ml"
    rate: float = Field(..., ge=0)
    pouches_per_crate: int = Field(default=12, gt=0)
    is_active: bool = True
    display_order: Optional[int] = 0

class ProductUpdate(BaseModel):
    brand: Optional[str] = None
    name: Optional[str] = None
    name_mr: Optional[str] = None
    pack_size: Optional[str] = None
    rate: Optional[float] = Field(None, ge=0)
    pouches_per_crate: Optional[int] = Field(None, gt=0)
    is_active: Optional[bool] = None
    display_order: Optional[int] = None

class BatchRatesUpdate(BaseModel):
    rates: Dict[str, float]  # { "gf": 71.5, "cf": 71.0 }

# --- Retailer Schemas ---
class RetailerCreate(BaseModel):
    id: str = Field(..., min_length=1, max_length=50)
    name: str
    shop_name: Optional[str] = None
    phone: Optional[str] = None
    route: str = "Kothrud"
    address: Optional[str] = None
    credit_limit: float = 10000.00
    opening_balance: float = 0.00
    initial_crates: Optional[Dict[str, int]] = None
    is_active: bool = True

class RetailerUpdate(BaseModel):
    name: Optional[str] = None
    shop_name: Optional[str] = None
    phone: Optional[str] = None
    route: Optional[str] = None
    address: Optional[str] = None
    credit_limit: Optional[float] = None
    opening_balance: Optional[float] = None
    initial_crates: Optional[Dict[str, int]] = None
    is_active: Optional[bool] = None

# --- Orders Schemas ---
class OrderCreate(BaseModel):
    id: Optional[str] = None
    retailer_id: str
    order_date: Optional[date] = None
    order_time: Optional[str] = None
    source: str = "App"
    status: str = "Pending"
    items: Dict[str, float]  # { "gf": 24, "cf": 12 }
    is_late: bool = False
    note: Optional[str] = None

class OrderUpdate(BaseModel):
    status: Optional[str] = None
    items: Optional[Dict[str, float]] = None
    note: Optional[str] = None

# --- Daily Register Schemas ---
class RegisterCellUpdate(BaseModel):
    register_date: str  # YYYY-MM-DD
    retailer_id: str
    product_id: str
    ordered_pouches: Optional[float] = 0
    is_zero_confirmed: bool = False

class RegisterBatchUpdate(BaseModel):
    register_date: str
    entries: List[RegisterCellUpdate]

class LockRegisterRequest(BaseModel):
    register_date: str
    finalized_by: Optional[str] = "admin"

class ReopenRegisterRequest(BaseModel):
    register_date: str
    reason: str = Field(..., min_length=3)

# --- Crate Transactions Schemas ---
class CrateTransactionCreate(BaseModel):
    record_date: str  # YYYY-MM-DD
    retailer_id: str
    brand: str = "Total"
    issued_crates: int = 0
    returned_crates: int = 0
    loose_pouches: int = 0
    capacity: int = 12
    source: str = "register"
    note: Optional[str] = None

# --- Daily Bills Schemas ---
class BillGenerateRequest(BaseModel):
    bill_date: str  # YYYY-MM-DD
    retailer_id: str

# --- Payment Schemas ---
class PaymentCreate(BaseModel):
    payment_date: str  # YYYY-MM-DD
    retailer_id: str
    amount: float = Field(..., gt=0)
    payment_mode: str = "Cash"
    upi_ref: Optional[str] = None
    status: str = "Confirmed"
    allocation: str = "Account"
    notes: Optional[str] = None

class PaymentVoidRequest(BaseModel):
    void_reason: str = Field(..., min_length=3)

# --- Settings & Audit Schemas ---
class SettingsUpdate(BaseModel):
    distributor_name: Optional[str] = None
    distributor_phone: Optional[str] = None
    distributor_address: Optional[str] = None
    cut_off_time: Optional[str] = None
    currency_symbol: Optional[str] = None
    default_crate_deposit: Optional[float] = None
    upi_vpa: Optional[str] = None
    upi_payee_name: Optional[str] = None
    crate_alert_high: Optional[int] = None
    days_alert_no_return: Optional[int] = None
    invoice_prefix: Optional[str] = None
    payment_modes: Optional[str] = None
    auto15_enabled: Optional[bool] = None
    auth_enabled: Optional[bool] = None

class AuditLogCreate(BaseModel):
    action: str
    performed_by: Optional[str] = "Staff"
    details: Optional[Any] = None

# --- Migration & Backup Schemas ---
class MigrationPayload(BaseModel):
    prod: Optional[List[Dict[str, Any]]] = None
    ret: Optional[List[Dict[str, Any]]] = None
    orders: Optional[Dict[str, Dict[str, Dict[str, float]]]] = None
    tx: Optional[List[Dict[str, Any]]] = None
    pay: Optional[List[Dict[str, Any]]] = None
    cfg: Optional[Dict[str, Any]] = None
    audit: Optional[List[Dict[str, Any]]] = None
    fin: Optional[Dict[str, Any]] = None
    snap: Optional[Dict[str, Dict[str, float]]] = None

-- ============================================================================
-- Milk Man Dairy ERP - Complete Production PostgreSQL Schema (Migration 001)
-- Safe, Normalized, Transactional, Route-based Pune Dairy Distribution
-- ============================================================================

-- Schema migrations tracking table
CREATE TABLE IF NOT EXISTS schema_migrations (
    version INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    applied_at TIMESTAMPTZ DEFAULT NOW()
);

-- 1. SYSTEM SETTINGS
CREATE TABLE IF NOT EXISTS system_settings (
    id TEXT PRIMARY KEY DEFAULT 'global',
    distributor_name TEXT NOT NULL DEFAULT 'निखिल दुध डेअरी (Nikhil Milk Dairy Pune)',
    distributor_phone TEXT DEFAULT '+91 98220 11223',
    distributor_address TEXT DEFAULT 'Shop 12, Market Yard, Pune, Maharashtra',
    cut_off_time TIME NOT NULL DEFAULT '16:00:00',
    currency_symbol TEXT NOT NULL DEFAULT '₹',
    default_crate_deposit NUMERIC(10,2) DEFAULT 0.00,
    upi_vpa TEXT DEFAULT 'milkdistributor@upi',
    upi_payee_name TEXT DEFAULT 'Nikhil Milk Dairy Pune',
    crate_alert_high INTEGER DEFAULT 25,
    days_alert_no_return INTEGER DEFAULT 5,
    invoice_prefix TEXT DEFAULT 'INV',
    payment_modes TEXT DEFAULT 'Cash,UPI,Bank Transfer,Cheque,Other',
    auto15_enabled BOOLEAN DEFAULT true,
    auth_enabled BOOLEAN DEFAULT true,
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 2. ADMIN USERS & AUTHENTICATION
CREATE TABLE IF NOT EXISTS admin_users (
    id SERIAL PRIMARY KEY,
    username TEXT UNIQUE NOT NULL,
    password_hash TEXT NOT NULL,
    salt TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'admin',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    last_login TIMESTAMPTZ
);

-- 3. PRODUCTS CATALOG
CREATE TABLE IF NOT EXISTS products (
    id TEXT PRIMARY KEY,
    brand TEXT NOT NULL,
    name TEXT NOT NULL,
    name_mr TEXT,
    pack_size TEXT DEFAULT '500ml',
    rate NUMERIC(10,2) NOT NULL CHECK (rate >= 0),
    pouches_per_crate INTEGER NOT NULL DEFAULT 12 CHECK (pouches_per_crate > 0),
    is_active BOOLEAN NOT NULL DEFAULT true,
    display_order INTEGER DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 4. RETAILERS & CUSTOMERS
CREATE TABLE IF NOT EXISTS retailers (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    shop_name TEXT,
    phone TEXT,
    route TEXT NOT NULL DEFAULT 'Kothrud',
    address TEXT,
    credit_limit NUMERIC(10,2) DEFAULT 10000.00,
    opening_balance NUMERIC(10,2) DEFAULT 0.00,
    initial_crates JSONB DEFAULT '{"Gokul": 10, "Chitale": 8, "Amul": 4, "Shivanand": 2}'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 5. ORDERS (Order Intake)
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    order_date DATE NOT NULL DEFAULT CURRENT_DATE,
    order_time TIME NOT NULL DEFAULT CURRENT_TIME,
    source TEXT NOT NULL DEFAULT 'App' CHECK (source IN ('App', 'Phone', 'WhatsApp', 'Manual')),
    status TEXT NOT NULL DEFAULT 'Pending' CHECK (status IN ('Pending', 'Posted', 'Cancelled')),
    items JSONB NOT NULL,
    is_late BOOLEAN NOT NULL DEFAULT false,
    posted_to_register BOOLEAN NOT NULL DEFAULT false,
    note TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 6. DAILY REGISTER (Core delivery quantities per retailer, product & date)
CREATE TABLE IF NOT EXISTS daily_register (
    id SERIAL PRIMARY KEY,
    register_date DATE NOT NULL,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    ordered_pouches INTEGER DEFAULT 0,
    is_zero_confirmed BOOLEAN DEFAULT false,
    locked BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(register_date, retailer_id, product_id)
);

-- 7. FROZEN RATE SNAPSHOTS & FINALIZED DATES
CREATE TABLE IF NOT EXISTS daily_rate_snapshots (
    register_date DATE NOT NULL,
    product_id TEXT NOT NULL REFERENCES products(id) ON DELETE RESTRICT,
    rate NUMERIC(10,2) NOT NULL,
    PRIMARY KEY (register_date, product_id)
);

CREATE TABLE IF NOT EXISTS finalized_dates (
    register_date DATE PRIMARY KEY,
    finalized_at TIMESTAMPTZ DEFAULT NOW(),
    finalized_by TEXT DEFAULT 'admin',
    is_finalized BOOLEAN DEFAULT true
);

-- 8. CRATE TRANSACTIONS & MOVEMENTS
CREATE TABLE IF NOT EXISTS crate_transactions (
    id SERIAL PRIMARY KEY,
    record_date DATE NOT NULL,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    brand TEXT NOT NULL DEFAULT 'Total',
    issued_crates INTEGER NOT NULL DEFAULT 0,
    returned_crates INTEGER NOT NULL DEFAULT 0,
    loose_pouches INTEGER NOT NULL DEFAULT 0,
    capacity INTEGER NOT NULL DEFAULT 12,
    source TEXT DEFAULT 'register',
    note TEXT,
    is_void BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Aggregated daily crate balances
CREATE TABLE IF NOT EXISTS crate_records (
    id SERIAL PRIMARY KEY,
    record_date DATE NOT NULL,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    brand TEXT NOT NULL,
    opening_crates INTEGER NOT NULL DEFAULT 0,
    issued_crates INTEGER NOT NULL DEFAULT 0,
    returned_crates INTEGER NOT NULL DEFAULT 0,
    closing_crates INTEGER GENERATED ALWAYS AS (opening_crates + issued_crates - returned_crates) STORED,
    note TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(record_date, retailer_id, brand)
);

-- 9. DAILY BILLS & INVOICES
CREATE TABLE IF NOT EXISTS daily_bills (
    id SERIAL PRIMARY KEY,
    invoice_number TEXT NOT NULL UNIQUE,
    bill_date DATE NOT NULL,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    line_items JSONB NOT NULL,
    milk_total NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    prev_outstanding NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    today_bill NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    paid_amount NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    balance_due NUMERIC(10,2) NOT NULL DEFAULT 0.00,
    is_finalized BOOLEAN DEFAULT false,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    UNIQUE(bill_date, retailer_id)
);

-- 10. PAYMENTS & COLLECTIONS
CREATE TABLE IF NOT EXISTS payments (
    id SERIAL PRIMARY KEY,
    receipt_no TEXT NOT NULL UNIQUE,
    payment_date DATE NOT NULL,
    retailer_id TEXT NOT NULL REFERENCES retailers(id) ON DELETE RESTRICT,
    amount NUMERIC(10,2) NOT NULL CHECK (amount > 0),
    payment_mode TEXT NOT NULL CHECK (payment_mode IN ('Cash', 'UPI', 'Bank Transfer', 'Cheque', 'Other', 'Online')),
    upi_ref TEXT,
    status TEXT NOT NULL DEFAULT 'Confirmed' CHECK (status IN ('Confirmed', 'Pending Verification', 'Voided')),
    allocation TEXT DEFAULT 'Account',
    void_reason TEXT,
    notes TEXT,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- 11. AUDIT LOGS
CREATE TABLE IF NOT EXISTS audit_logs (
    id SERIAL PRIMARY KEY,
    action TEXT NOT NULL,
    performed_by TEXT NOT NULL DEFAULT 'Admin',
    details JSONB,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- ============================================================================
-- PERFORMANCE INDEXES
-- ============================================================================
CREATE INDEX IF NOT EXISTS idx_daily_reg_date ON daily_register(register_date);
CREATE INDEX IF NOT EXISTS idx_daily_reg_ret ON daily_register(retailer_id);
CREATE INDEX IF NOT EXISTS idx_crate_tx_date ON crate_transactions(record_date);
CREATE INDEX IF NOT EXISTS idx_crate_tx_ret ON crate_transactions(retailer_id);
CREATE INDEX IF NOT EXISTS idx_bills_date ON daily_bills(bill_date);
CREATE INDEX IF NOT EXISTS idx_bills_ret ON daily_bills(retailer_id);
CREATE INDEX IF NOT EXISTS idx_payments_date ON payments(payment_date);
CREATE INDEX IF NOT EXISTS idx_payments_ret ON payments(retailer_id);
CREATE INDEX IF NOT EXISTS idx_orders_date ON orders(order_date);
CREATE INDEX IF NOT EXISTS idx_orders_ret ON orders(retailer_id);

-- Register migration 001
INSERT INTO schema_migrations (version, name) VALUES (1, '001_initial_schema')
ON CONFLICT (version) DO NOTHING;

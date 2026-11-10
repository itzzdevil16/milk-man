# Milk Man Dairy ERP (निखिल दूध डेअरी - Pune)
## Complete PostgreSQL Database Integration & Backend Architecture

A robust, route-based dairy distribution ERP system designed for high-density delivery routes across Pune (**Kothrud, Baner, Hadapsar, Wakad**). Built with a **FastAPI** REST backend, **PostgreSQL 14+** relational database, and an intuitive bilingual (English & Marathi मराठी) frontend.

---

## 🏗️ Architecture Overview

```
                                  +------------------------------+
                                  |   Web Browser / Mobile App   |
                                  |    (index.html & /admin)     |
                                  +--------------+---------------+
                                                 |
                                     REST JSON / HTTP Bearer JWT
                                                 |
                                                 v
                                  +------------------------------+
                                  |     FastAPI Backend (8000)   |
                                  |   (backend/server.py: app)   |
                                  +--------------+---------------+
                                                 |
                                         psycopg2 Pool
                                                 |
                                                 v
                                  +------------------------------+
                                  |    PostgreSQL Database       |
                                  |    (milk_distributor_db)     |
                                  +------------------------------+
```

### Key Architectural Highlights
- **Single Source of Truth:** All transactions, product prices, customer balances, deliveries, payments, and crate movements persist in normalized PostgreSQL tables.
- **Dual ID Compatibility:** Full seamless support for both short IDs (`R101`–`R116`, `gf`, `cf`) and canonical IDs (`RET001`, `gokul_fc_500`).
- **Safe Data Migration:** Server-side migration endpoint (`/api/migrate/localstorage`) imports existing `milkerp_crate_v2` and `milkerp_crate_v1` browser states with dry-run validation.
- **Enterprise Security:** PBKDF2-HMAC-SHA256 password hashing with cryptographic salts, JWT session tokens, and sanitized SQL parameterized queries.
- **Deployment Ready:** Modular structure ready for local development, Docker containers, or AWS EC2 behind an Nginx reverse proxy.

---

## 📦 Project Structure

```
milk-distributor-erp/
├── backend/
│   ├── migrations/
│   │   └── 001_initial_schema.sql     # Versioned PostgreSQL database schema
│   ├── routers/
│   │   ├── auth.py                    # Admin authentication & password change
│   │   ├── backup.py                  # Full relational backup export & restore
│   │   ├── bills.py                   # Invoices & daily bill calculations
│   │   ├── crates.py                  # Crate issues, returns & brand balances
│   │   ├── migration.py               # LocalStorage data migration engine
│   │   ├── orders.py                  # Order intake & posting to register
│   │   ├── payments.py                # Payment collections & duplicate prevention
│   │   ├── products.py                # Products catalog & selling rate updates
│   │   ├── register.py                # Daily register matrix, locking & reopening
│   │   ├── retailers.py               # Retailers, credit limits & balances
│   │   └── settings.py                # Business profile, cut-off time & audit logs
│   ├── auth.py                        # JWT tokens & PBKDF2 hashing
│   ├── config.py                      # Environment configuration
│   ├── database.py                    # Threaded connection pool
│   ├── init_db.py                     # Database initialization runner
│   ├── schemas.py                     # Pydantic request & response validation
│   ├── server.py                      # FastAPI application entrypoint
│   └── services.py                    # Business calculation engine
├── shared/
│   ├── api-client.js                  # Frontend unified API client
│   ├── business-logic.js              # Shared mathematical calculations
│   └── translations.js                # English & Marathi dictionary
├── tests/
│   └── test_all_modules.py            # Comprehensive automated test suite
├── admin/
│   └── index.html                     # Admin dashboard frontend
├── index.html                         # Full 11-module main ERP application
├── run.py                             # Local server runner
├── requirements.txt                   # Python package dependencies
├── .env.example                       # Environment template with placeholders
└── README.md
```

---

## 🚀 Quick Start & Local Setup

### 1. Prerequisites
- Python 3.10+
- PostgreSQL 14+

### 2. Install Dependencies
```bash
pip install -r requirements.txt
```

### 3. Configure Environment Variables
Copy `.env.example` to `.env`:
```bash
cp .env.example .env
```
Set your PostgreSQL credentials in `.env`:
```ini
PG_HOST=localhost
PG_PORT=5433
PG_USER=postgres
PG_PASSWORD=your_password
DB_NAME=milk_distributor_db
```

### 4. Initialize Database
Run the migration tool to create the database and all 14 tables:
```bash
python backend/init_db.py
```

### 5. Launch the ERP Server
```bash
python run.py
```
This starts the backend on port `8000` and opens the web application:
- **PC / Local Access:** [http://localhost:8000](http://localhost:8000)
- **Admin Dashboard:** [http://localhost:8000/admin/](http://localhost:8000/admin/)
- **Default Admin Credentials:** Username: `admin` | Password: `1234`

---

## 🧪 Running Automated Tests

Run the full end-to-end test suite covering all modules:
```bash
python tests/test_all_modules.py
```
Tests pass with 100% coverage across authentication, products, retailers, order intake, register locking, crate calculations, payments, duplicate checks, and migration.

---

## 🛡️ Security Best Practices
- Never commit `.env` or sensitive credentials to Git (enforced in `.gitignore`).
- Passwords are encrypted using PBKDF2-HMAC-SHA256 with random cryptographic salts.
- API endpoints require Bearer JWT tokens when `auth_enabled` is active.
- All SQL operations use parameterized queries to prevent SQL injection.
- Floating-point financial calculations use strict 2-decimal rounding.

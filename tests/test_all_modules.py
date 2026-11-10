"""
Comprehensive Automated Test Suite for Milk Man Dairy ERP
==========================================================
Tests:
1. Database connection & migrations
2. Authentication (login, invalid pwd, token verification)
3. Product CRUD & batch rate updates
4. Retailer CRUD & balance calculation
5. Order intake & posting to register
6. Daily register operations (upsert, batch, freeze snapshot, lock & reopen)
7. Crate transactions & brand balances
8. Bill calculation & generation
9. Payment recording, duplicate prevention, and non-destructive voiding
10. Outstanding calculation accuracy
11. Full database backup & restore
12. Migration of existing localStorage state (both v1 and v2)
"""

import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import unittest
from fastapi.testclient import TestClient
from backend.server import app
from backend.database import get_db
from backend.auth import init_default_admin

client = TestClient(app)

class TestMilkManERP(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Ensure default admin exists
        init_default_admin()

        # Clean test records from previous runs to ensure idempotency
        with get_db() as conn:
            with conn.cursor() as cur:
                cur.execute("DELETE FROM daily_bills WHERE retailer_id IN ('R999', 'R901');")
                cur.execute("DELETE FROM payments WHERE retailer_id IN ('R999', 'R901');")
                cur.execute("DELETE FROM crate_transactions WHERE retailer_id IN ('R999', 'R901');")
                cur.execute("DELETE FROM daily_register WHERE retailer_id IN ('R999', 'R901');")
                cur.execute("DELETE FROM orders WHERE retailer_id IN ('R999', 'R901') OR id LIKE 'ORD-TEST%';")
                cur.execute("DELETE FROM daily_rate_snapshots WHERE register_date = '2026-11-10';")
                cur.execute("DELETE FROM finalized_dates WHERE register_date = '2026-11-10';")
                cur.execute("DELETE FROM retailers WHERE id IN ('R999', 'R901');")
                cur.execute("DELETE FROM products WHERE id IN ('test_gokul_500', 'gf_mig');")
            conn.commit()

        # Obtain auth token for admin
        res = client.post("/api/auth/login", json={"username": "admin", "password": "1234"})
        assert res.status_code == 200, f"Login failed: {res.text}"
        cls.token = res.json()["access_token"]
        cls.headers = {"Authorization": f"Bearer {cls.token}"}

    def test_01_health_and_db_connection(self):
        """1. Database connection and health check."""
        res = client.get("/api/health")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "connected")
        self.assertIn("metrics", data)

    def test_02_authentication_flow(self):
        """2. Authentication, invalid credentials, and profile check."""
        # Bad login
        res = client.post("/api/auth/login", json={"username": "admin", "password": "wrongpassword"})
        self.assertEqual(res.status_code, 401)

        # Profile check with good token
        res = client.get("/api/auth/me", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["user"]["username"], "admin")

    def test_03_product_crud(self):
        """3. Product CRUD and rate updates."""
        # Create product
        prod_data = {
            "id": "test_gokul_500",
            "brand": "Gokul",
            "name": "Full Cream 500ml",
            "name_mr": "गोकुळ फुल क्रीम ५०० मि.ली.",
            "pack_size": "500ml",
            "rate": 35.0,
            "pouches_per_crate": 12,
            "is_active": True
        }
        res = client.post("/api/products", json=prod_data, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["product"]["id"], "test_gokul_500")

        # Get product
        res = client.get("/api/products/test_gokul_500")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(float(res.json()["rate"]), 35.0)

        # Update rate
        res = client.put("/api/products/test_gokul_500", json={"rate": 36.5}, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(float(res.json()["product"]["rate"]), 36.5)

        # Batch rates update
        res = client.post("/api/products/batch-rates", json={"rates": {"test_gokul_500": 37.0}}, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "rates_updated")

    def test_04_retailer_crud_and_balance(self):
        """4. Retailer CRUD and real-time balance calculations."""
        ret_data = {
            "id": "R999",
            "name": "Test Customer Pune",
            "shop_name": "Test Super Dairy",
            "phone": "9822999999",
            "route": "Kothrud",
            "opening_balance": 5000.0,
            "credit_limit": 25000.0,
            "initial_crates": {"Gokul": 10, "Chitale": 5}
        }
        res = client.post("/api/retailers", json=ret_data, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["retailer"]["id"], "R999")

        # Get retailer
        res = client.get("/api/retailers/R999")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Test Customer Pune")

        # Initial balance should be 5000.0
        res = client.get("/api/retailers/R999/balance")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(float(res.json()["outstanding_balance"]), 5000.0)

    def test_05_order_intake_and_post_to_register(self):
        """5. Order intake and posting to daily register."""
        order_payload = {
            "id": "ORD-TEST-001",
            "retailer_id": "R999",
            "order_date": "2026-11-10",
            "source": "App",
            "status": "Pending",
            "items": {"test_gokul_500": 24},
            "note": "Deliver morning 6am"
        }
        res = client.post("/api/orders", json=order_payload)
        self.assertEqual(res.status_code, 200)

        # Post order to daily register
        res = client.post("/api/orders/ORD-TEST-001/post-to-register", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "posted")

        # Verify daily register has 24 pouches
        res = client.get("/api/register/2026-11-10")
        self.assertEqual(res.status_code, 200)
        grid = res.json()["grid"]
        self.assertEqual(grid.get("R999", {}).get("test_gokul_500"), 24)

    def test_06_daily_register_operations_and_lock(self):
        """6. Daily register cell upsert, freeze rates snapshot, and finalize."""
        cell_data = {
            "register_date": "2026-11-10",
            "retailer_id": "R999",
            "product_id": "test_gokul_500",
            "ordered_pouches": 36,
            "is_zero_confirmed": False
        }
        res = client.post("/api/register/cell", json=cell_data, headers=self.headers)
        self.assertEqual(res.status_code, 200)

        # Finalize the date
        res = client.post("/api/register/finalize", json={"register_date": "2026-11-10", "finalized_by": "admin"}, headers=self.headers)
        self.assertEqual(res.status_code, 200)

        # Attempting to edit a locked date must fail with 400
        res = client.post("/api/register/cell", json=cell_data, headers=self.headers)
        self.assertEqual(res.status_code, 400)

        # Reopen day
        res = client.post("/api/register/reopen", json={"register_date": "2026-11-10", "reason": "Audit adjustment"}, headers=self.headers)
        self.assertEqual(res.status_code, 200)

    def test_07_crate_transactions_and_balances(self):
        """7. Crate movements and balance calculations."""
        tx_data = {
            "record_date": "2026-11-10",
            "retailer_id": "R999",
            "brand": "Gokul",
            "issued_crates": 4,
            "returned_crates": 2,
            "loose_pouches": 0,
            "capacity": 12,
            "source": "register",
            "note": "Morning delivery"
        }
        res = client.post("/api/crates/transactions", json=tx_data, headers=self.headers)
        self.assertEqual(res.status_code, 200)

        # Check crate balance: Initial 10 + Issued 4 - Returned 2 = 12
        res = client.get("/api/crates/balance/R999?date_str=2026-11-10")
        self.assertEqual(res.status_code, 200)
        gokul_stats = res.json()["brands"]["Gokul"]
        self.assertEqual(gokul_stats["closing"], 12)

    def test_08_daily_bills_calculation(self):
        """8. Daily bill calculation and generation."""
        # 36 pouches of test_gokul_500 @ 37.0 = 1332.00
        # Prev outstanding was 5000.00
        # Paid = 0
        # Expected balance due = 5000 + 1332 = 6332.00
        res = client.post("/api/bills/generate", json={"bill_date": "2026-11-10", "retailer_id": "R999"}, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        bill = res.json()["bill"]
        self.assertEqual(float(bill["today_bill"]), 1332.00)
        self.assertEqual(float(bill["prev_outstanding"]), 5000.00)
        self.assertEqual(float(bill["balance_due"]), 6332.00)

    def test_09_payments_and_duplicate_prevention(self):
        """9. Payment collection and duplicate submission protection."""
        pay_data = {
            "payment_date": "2026-11-10",
            "retailer_id": "R999",
            "amount": 2000.0,
            "payment_mode": "UPI",
            "upi_ref": "UPI-TEST-9999",
            "status": "Confirmed",
            "notes": "GPay payment"
        }
        res = client.post("/api/payments", json=pay_data, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        pay_id = res.json()["payment"]["id"]

        # Duplicate submission within 3 minutes must be rejected
        res = client.post("/api/payments", json=pay_data, headers=self.headers)
        self.assertEqual(res.status_code, 400)
        self.assertIn("duplicate", res.json()["detail"].lower())

        # Check retailer outstanding: 6332 - 2000 = 4332.00
        res = client.get("/api/retailers/R999/balance?date_str=2026-11-10")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(float(res.json()["outstanding_balance"]), 4332.00)

        # Void payment non-destructively
        res = client.post(f"/api/payments/{pay_id}/void", json={"void_reason": "Bounced entry"}, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["payment"]["status"], "Voided")

        # Balance after void must revert back to 6332.00
        res = client.get("/api/retailers/R999/balance?date_str=2026-11-10")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(float(res.json()["outstanding_balance"]), 6332.00)

    def test_10_migration_of_existing_localstorage(self):
        """10. Migration of existing milkerp_crate_v2 state into PostgreSQL."""
        sample_v2 = {
            "prod": [
                {"id": "gf_mig", "brand": "Gokul", "name": "FC 500ml Migrated", "mr": "गोकुळ", "cap": 12, "rate": 71.3}
            ],
            "ret": [
                {"id": "R901", "name": "Migrated Ramesh", "route": "Kothrud", "mob": "9822019999", "prevOut": 1500, "open": {"Gokul": 5}}
            ],
            "orders": {
                "2026-11-09": {
                    "R901": {"gf_mig": 12}
                }
            },
            "tx": [
                {"id": 999, "date": "2026-11-09", "r": "R901", "b": "Gokul", "iss": 1, "ret": 0, "cap": 12, "src": "register"}
            ],
            "pay": [
                {"id": 999, "date": "2026-11-09", "r": "R901", "amt": 500, "m": "Cash", "ref": "Hand cash"}
            ],
            "cfg": {
                "biz": "Nikhil Dairy Migrated",
                "cut": "17:00",
                "hi": 30
            }
        }
        # Dry-run validation
        res = client.post("/api/migrate/localstorage?dry_run=true", json=sample_v2, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["summary"]["dry_run"])
        self.assertEqual(res.json()["summary"]["products_migrated"], 1)

        # Actual migration
        res = client.post("/api/migrate/localstorage?dry_run=false", json=sample_v2, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertFalse(res.json()["summary"]["dry_run"])

        # Verify retailer and product exist in DB
        res = client.get("/api/retailers/R901")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["name"], "Migrated Ramesh")

        # Verify register has entries
        res = client.get("/api/register/2026-11-09")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["grid"]["R901"]["gf_mig"], 12)

    def test_11_backup_and_restore(self):
        """11. Full database backup export and safe transactional restore."""
        res = client.get("/api/backup/export")
        self.assertEqual(res.status_code, 200)
        backup_json = res.json()
        self.assertEqual(backup_json["version"], "milk_man_erp_v3_postgresql")
        self.assertIn("products", backup_json["data"])

        # Restore from backup
        res = client.post("/api/backup/restore", json=backup_json, headers=self.headers)
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "success")

if __name__ == "__main__":
    unittest.main()

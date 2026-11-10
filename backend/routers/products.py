"""
Products & Pricing API Router
=============================
CRUD and rate management for milk and dairy products.
"""

from fastapi import APIRouter, HTTPException, Depends
from typing import Optional
from backend.database import get_db
from backend.auth import get_current_admin
from backend.schemas import ProductCreate, ProductUpdate, BatchRatesUpdate

router = APIRouter(prefix="/api/products", tags=["Products & Pricing"])

@router.get("")
def list_products(active_only: bool = False):
    """Lists products ordered by display order."""
    with get_db() as conn:
        with conn.cursor() as cur:
            sql = "SELECT id, brand, name, name_mr, pack_size, rate, pouches_per_crate, is_active, display_order FROM products"
            if active_only:
                sql += " WHERE is_active = true"
            sql += " ORDER BY display_order ASC, id ASC;"
            cur.execute(sql)
            return cur.fetchall()

@router.get("/{product_id}")
def get_product(product_id: str):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products WHERE id = %s;", (product_id,))
            prod = cur.fetchone()
            if not prod:
                raise HTTPException(status_code=404, detail="Product not found")
            return prod

@router.post("")
def create_product(payload: ProductCreate, current_user: dict = Depends(get_current_admin)):
    """Creates a new product with custom brand, packaging, and rate."""
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("""
                INSERT INTO products (id, brand, name, name_mr, pack_size, rate, pouches_per_crate, is_active, display_order)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    brand = EXCLUDED.brand,
                    name = EXCLUDED.name,
                    name_mr = EXCLUDED.name_mr,
                    rate = EXCLUDED.rate,
                    pouches_per_crate = EXCLUDED.pouches_per_crate,
                    is_active = EXCLUDED.is_active,
                    updated_at = NOW()
                RETURNING *;
            """, (
                payload.id, payload.brand, payload.name, payload.name_mr or payload.name,
                payload.pack_size or "500ml", payload.rate, payload.pouches_per_crate,
                payload.is_active, payload.display_order or 0
            ))
            created = cur.fetchone()
            conn.commit()
            return {"status": "created", "product": created}

@router.put("/{product_id}")
def update_product(product_id: str, payload: ProductUpdate, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM products WHERE id = %s;", (product_id,))
            prod = cur.fetchone()
            if not prod:
                raise HTTPException(status_code=404, detail="Product not found")

            brand = payload.brand if payload.brand is not None else prod["brand"]
            name = payload.name if payload.name is not None else prod["name"]
            name_mr = payload.name_mr if payload.name_mr is not None else prod["name_mr"]
            pack_size = payload.pack_size if payload.pack_size is not None else prod["pack_size"]
            rate = payload.rate if payload.rate is not None else prod["rate"]
            cap = payload.pouches_per_crate if payload.pouches_per_crate is not None else prod["pouches_per_crate"]
            active = payload.is_active if payload.is_active is not None else prod["is_active"]
            order = payload.display_order if payload.display_order is not None else prod["display_order"]

            cur.execute("""
                UPDATE products
                SET brand = %s, name = %s, name_mr = %s, pack_size = %s, rate = %s,
                    pouches_per_crate = %s, is_active = %s, display_order = %s, updated_at = NOW()
                WHERE id = %s
                RETURNING *;
            """, (brand, name, name_mr, pack_size, rate, cap, active, order, product_id))
            updated = cur.fetchone()
            conn.commit()
            return {"status": "updated", "product": updated}

@router.post("/batch-rates")
def update_batch_rates(payload: BatchRatesUpdate, current_user: dict = Depends(get_current_admin)):
    """Updates selling rates for multiple products simultaneously."""
    with get_db() as conn:
        with conn.cursor() as cur:
            for pid, new_rate in payload.rates.items():
                cur.execute("UPDATE products SET rate = %s, updated_at = NOW() WHERE id = %s;", (new_rate, pid))
            conn.commit()
            return {"status": "rates_updated", "count": len(payload.rates)}

@router.delete("/{product_id}")
def deactivate_product(product_id: str, current_user: dict = Depends(get_current_admin)):
    with get_db() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE products SET is_active = false, updated_at = NOW() WHERE id = %s;", (product_id,))
            conn.commit()
            return {"status": "deactivated", "product_id": product_id}

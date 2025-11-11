# src/api/app.py

from fastapi import FastAPI, HTTPException, Depends, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, conint, confloat
from typing import Optional
import oracledb

from src.logic.db import get_conn, rows_to_dicts
from src.api.auth import router as auth_router


# ----------------------------
# App & Middleware
# ----------------------------
app = FastAPI(title="Farmer Marketplace API")

# Single CORS block (keep it simple)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000", "http://192.168.1.2:3000", "*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Auth routes
app.include_router(auth_router, prefix="/auth", tags=["Authentication"])


# ----------------------------
# Health & global errors
# ----------------------------
@app.get("/")
def root():
    return {"message": "✅ Farmer Marketplace API is Running!"}


@app.exception_handler(Exception)
async def global_exception_handler(request, exc):
    return JSONResponse(status_code=500, content={"error": str(exc)})


# ----------------------------
# Schemas
# ----------------------------
class FarmerIn(BaseModel):
    name: str
    contact: str
    location: str


class ProductIn(BaseModel):
    farmer_id: conint(gt=0)
    name: str
    category: str
    price: confloat(gt=0)
    stock: conint(ge=0)
    image_url: Optional[str] = None


class OrderIn(BaseModel):
    product_id: conint(gt=0)
    buyer_name: str
    quantity: conint(gt=0)


# Small helper for RETURNING id vars (handles thin/var behavior)
def _as_int_id(id_var) -> int:
    val = id_var.getvalue()
    try:
        return int(val if not isinstance(val, (list, tuple)) else val[0])
    except Exception:
        # last resort
        return int(val)


# ----------------------------
# FARMERS
# ----------------------------
@app.get("/farmers/")
def get_farmers():
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT farmer_id, name, contact, location
            FROM SYSTEM.farmers
            ORDER BY farmer_id
            """
        )
        return rows_to_dicts(cur, cur.fetchall())


@app.post("/farmers/")
def add_farmer(farmer: FarmerIn):
    with get_conn() as conn:
        cur = conn.cursor()
        id_var = cur.var(oracledb.NUMBER)
        cur.execute(
            """
            INSERT INTO SYSTEM.farmers (name, contact, location)
            VALUES (:name, :contact, :location)
            RETURNING farmer_id INTO :id
            """,
            {"name": farmer.name, "contact": farmer.contact, "location": farmer.location, "id": id_var},
        )
        new_id = _as_int_id(id_var)
        conn.commit()
        return {"message": "Farmer added", "farmer_id": new_id}


@app.get("/farmers/{farmer_id}")
def get_farmer(farmer_id: int):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT * FROM SYSTEM.farmers WHERE farmer_id = :id", {"id": farmer_id})
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, detail="Farmer not found")
        return rows_to_dicts(cur, [row])[0]


# ----------------------------
# PRODUCTS
# ----------------------------
@app.get("/products/")
def list_products(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    """
    Paginated list (prevents loading thousands at once).
    """
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM (
              SELECT
                p.product_id, p.farmer_id, p.name, p.category, p.price, p.stock, p.image_url,
                f.name AS farmer_name, f.location AS farmer_location,
                ROW_NUMBER() OVER (ORDER BY p.product_id) AS rn
              FROM SYSTEM.products p
              JOIN SYSTEM.farmers f ON f.farmer_id = p.farmer_id
            )
            WHERE rn > :offset AND rn <= :offset + :limit
            """,
            {"offset": offset, "limit": limit},
        )
        return rows_to_dicts(cur, cur.fetchall())


@app.post("/products/")
def create_product(prod: ProductIn):
    with get_conn() as conn:
        cur = conn.cursor()

        # ensure farmer exists
        cur.execute("SELECT 1 FROM SYSTEM.farmers WHERE farmer_id = :id", {"id": prod.farmer_id})
        if not cur.fetchone():
            raise HTTPException(400, detail="farmer_id does not exist")

        id_var = cur.var(oracledb.NUMBER)
        cur.execute(
            """
            INSERT INTO SYSTEM.products (farmer_id, name, category, price, stock, image_url)
            VALUES (:farmer_id, :name, :category, :price, :stock, :image_url)
            RETURNING product_id INTO :id
            """,
            {
                "farmer_id": prod.farmer_id,
                "name": prod.name,
                "category": prod.category,
                "price": float(prod.price),
                "stock": int(prod.stock),
                "image_url": prod.image_url,
                "id": id_var,
            },
        )
        new_id = _as_int_id(id_var)
        conn.commit()
        return {"message": "Product created", "product_id": new_id}


@app.get("/products/{product_id}")
def get_product(product_id: int):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT p.*, f.name AS farmer_name, f.location AS farmer_location
            FROM SYSTEM.products p
            JOIN SYSTEM.farmers f ON f.farmer_id = p.farmer_id
            WHERE p.product_id = :id
            """,
            {"id": product_id},
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, detail="Product not found")
        return rows_to_dicts(cur, [row])[0]


# ----------------------------
# ORDERS
# ----------------------------
@app.get("/orders/")
def list_orders(
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT * FROM (
              SELECT
                o.order_id, o.product_id, o.buyer_name, o.quantity, o.total_price,
                p.name AS product_name, p.price AS unit_price,
                ROW_NUMBER() OVER (ORDER BY o.order_id) AS rn
              FROM SYSTEM.orders o
              JOIN SYSTEM.products p ON p.product_id = o.product_id
            )
            WHERE rn > :offset AND rn <= :offset + :limit
            """,
            {"offset": offset, "limit": limit},
        )
        return rows_to_dicts(cur, cur.fetchall())


@app.post("/orders/")
def create_order(order: OrderIn):
    with get_conn() as conn:
        cur = conn.cursor()
        try:
            # lock product row & get price/stock
            cur.execute(
                "SELECT price, stock FROM SYSTEM.products WHERE product_id = :id FOR UPDATE",
                {"id": order.product_id},
            )
            row = cur.fetchone()
            if not row:
                raise HTTPException(400, detail="product_id not found")
            unit_price, stock = float(row[0]), int(row[1])

            if order.quantity > stock:
                raise HTTPException(400, detail=f"Insufficient stock. Available={stock}")

            total = unit_price * order.quantity

            # insert order
            id_var = cur.var(oracledb.NUMBER)
            cur.execute(
                """
                INSERT INTO SYSTEM.orders (product_id, buyer_name, quantity, total_price)
                VALUES (:product_id, :buyer_name, :quantity, :total_price)
                RETURNING order_id INTO :id
                """,
                {
                    "product_id": order.product_id,
                    "buyer_name": order.buyer_name,
                    "quantity": int(order.quantity),
                    "total_price": total,
                    "id": id_var,
                },
            )
            new_order_id = _as_int_id(id_var)

            # decrement stock
            cur.execute(
                "UPDATE SYSTEM.products SET stock = stock - :q WHERE product_id = :pid",
                {"q": int(order.quantity), "pid": order.product_id},
            )

            conn.commit()
            return {"message": "Order placed", "order_id": new_order_id, "total_price": total}
        except:
            conn.rollback()
            raise


@app.get("/orders/by-buyer/{buyer_name}")
def get_orders_by_buyer(buyer_name: str):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT o.*, p.name AS product_name
            FROM SYSTEM.orders o
            JOIN SYSTEM.products p ON p.product_id = o.product_id
            WHERE LOWER(o.buyer_name) = :name
            ORDER BY o.order_id DESC
            """,
            {"name": buyer_name.lower()},
        )
        return rows_to_dicts(cur, cur.fetchall())


@app.get("/orders/by-farmer/{farmer_id}")
def get_orders_by_farmer(farmer_id: int):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            """
            SELECT o.*, p.name AS product_name, p.price AS unit_price
            FROM SYSTEM.orders o
            JOIN SYSTEM.products p ON p.product_id = o.product_id
            WHERE p.farmer_id = :fid
            ORDER BY o.order_id DESC
            """,
            {"fid": farmer_id},
        )
        return rows_to_dicts(cur, cur.fetchall())
#from typing import Optional
#from pydantic import BaseModel, confloat, conint

# add this model (below your schemas)
class ProductUpdate(BaseModel):
    farmer_id: Optional[conint(gt=0)]
    name: Optional[str]
    category: Optional[str]
    price: Optional[confloat(gt=0)]
    stock: Optional[conint(ge=0)]
    image_url: Optional[str] = None

# Add this endpoint (below create_product)
@app.put("/products/{product_id}")
def update_product(product_id: int, upd: ProductUpdate):
    with get_conn() as conn:
        cur = conn.cursor()
        # ensure product exists
        cur.execute("SELECT product_id FROM SYSTEM.products WHERE product_id = :id", {"id": product_id})
        if not cur.fetchone():
            raise HTTPException(404, detail="Product not found")

        # if farmer_id provided, ensure farmer exists
        if upd.farmer_id is not None:
            cur.execute("SELECT 1 FROM SYSTEM.farmers WHERE farmer_id = :id", {"id": upd.farmer_id})
            if not cur.fetchone():
                raise HTTPException(400, detail="farmer_id does not exist")

        # build dynamic update
        set_clauses = []
        params = {"pid": product_id}
        if upd.name is not None:
            set_clauses.append("name = :name"); params["name"] = upd.name
        if upd.category is not None:
            set_clauses.append("category = :category"); params["category"] = upd.category
        if upd.price is not None:
            set_clauses.append("price = :price"); params["price"] = float(upd.price)
        if upd.stock is not None:
            set_clauses.append("stock = :stock"); params["stock"] = int(upd.stock)
        if upd.image_url is not None:
            set_clauses.append("image_url = :image_url"); params["image_url"] = upd.image_url
        if upd.farmer_id is not None:
            set_clauses.append("farmer_id = :farmer_id"); params["farmer_id"] = upd.farmer_id

        if not set_clauses:
            return {"message": "No changes provided"}

        sql = "UPDATE SYSTEM.products SET " + ", ".join(set_clauses) + " WHERE product_id = :pid"
        cur.execute(sql, params)
        conn.commit()

        # return the updated row
        cur.execute("SELECT * FROM SYSTEM.products WHERE product_id = :id", {"id": product_id})
        row = cur.fetchone()
        return rows_to_dicts(cur, [row])[0]

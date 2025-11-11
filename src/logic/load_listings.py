import pandas as pd
from src.models.listing import Listing

def load_listings():
    df = pd.read_csv("C:\\Users\\prati\\OneDrive\\Documents\\bagwale\\Farmer-Market-palce\\data\\listings.csv")
    return [Listing(**row) for _, row in df.iterrows()]
import csv
import oracledb
from pathlib import Path

# === CONFIG ===
CSV_PATH = r"C:\Users\prati\OneDrive\Documents\bagwale\Farmer-Market-palce\data\listings.csv"  # <-- your actual path
DB_USER = "SYSTEM"
DB_PASSWORD = "newpassword"
DB_DSN =  "localhost:1521/XE" # change to XE if that’s your service name

# === CONNECT ===
conn = oracledb.connect(user=DB_USER, password=DB_PASSWORD, dsn=DB_DSN)
cur = conn.cursor()

# --- helper: create farmer if not exist ---
def get_or_create_farmer(name, location):
    cur.execute("""
        SELECT farmer_id FROM SYSTEM.farmers
        WHERE name = :name AND location = :location
    """, {"name": name, "location": location})
    r = cur.fetchone()
    if r:
        return int(r[0])
    id_var = cur.var(oracledb.NUMBER)
    cur.execute("""
        INSERT INTO SYSTEM.farmers (name, contact, location)
        VALUES (:name, :contact, :location)
        RETURNING farmer_id INTO :id
    """, {"name": name, "contact": "0000000000", "location": location, "id": id_var})
    return int(id_var.getvalue()[0])

# --- number cleanup ---
def to_float(v, default=0.0):
    try:
        if v is None or str(v).strip() == "": 
            return default
        return float(str(v).replace(",", "").strip())
    except:
        return default

# === LOAD CSV ===
path = Path(CSV_PATH)
if not path.exists():
    raise FileNotFoundError(f"CSV not found: {CSV_PATH}")

with path.open("r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    count = 0
    for row in reader:
        farmer_name = (row.get("farmer") or "Unknown").strip()
        location    = (row.get("district") or "Unknown").strip()
        crop        = (row.get("crop") or "Pomegranate").strip()
        market      = (row.get("market") or "").strip()
        price       = to_float(row.get("price"))
        grade       = (row.get("grade") or "").strip()
        freshness   = (row.get("freshness") or "").strip()
        image_url   = (row.get("image_url") or "").strip() or None
        status      = (row.get("status") or "").strip()

        # Product name format
        name = f"{crop} ({grade}, {freshness})".strip()
        category = "Fruit"
        stock = 100  # default

        farmer_id = get_or_create_farmer(farmer_name, location)

        id_var = cur.var(oracledb.NUMBER)
        cur.execute("""
            INSERT INTO SYSTEM.products (farmer_id, name, category, price, stock, image_url)
            VALUES (:farmer_id, :name, :category, :price, :stock, :image_url)
            RETURNING product_id INTO :id
        """, {
            "farmer_id": farmer_id,
            "name": name,
            "category": category,
            "price": price,
            "stock": stock,
            "image_url": image_url,
            "id": id_var
        })
        count += 1
        if count % 500 == 0:
            conn.commit()
            print(f"Inserted {count} rows...")

    conn.commit()
    print(f"✅ Done! Loaded {count} products from listings.csv")

cur.close()
conn.close()

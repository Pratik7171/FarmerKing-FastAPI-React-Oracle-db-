from fastapi import APIRouter, HTTPException, Depends
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from datetime import datetime, timedelta
import jwt
import hashlib
from src.logic.db import get_conn
import oracledb

SECRET_KEY = "secret-farmer-market"  # later move to .env
ALGORITHM = "HS256"

router = APIRouter()

# ==== Hash password ====
def hash_password(password: str) -> str:
    return hashlib.sha256(password.encode()).hexdigest()

# ==== Register (Sign Up) ====
@router.post("/register/")
def register(username: str, password: str, farmer_id: int):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("SELECT user_id FROM SYSTEM.farmer_users WHERE username = :u", {"u": username})
        if cur.fetchone():
            raise HTTPException(400, "Username already exists")

        hashed = hash_password(password)
        cur.execute(
            """
            INSERT INTO SYSTEM.farmer_users (username, password_hash, farmer_id)
            VALUES (:u, :p, :fid)
            """,
            {"u": username, "p": hashed, "fid": farmer_id}
        )
        conn.commit()
        return {"message": "Farmer registered successfully!"}

# ==== Login ====
@router.post("/login/")
def login(form_data: OAuth2PasswordRequestForm = Depends()):
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute(
            "SELECT user_id, password_hash, farmer_id FROM SYSTEM.farmer_users WHERE username = :u",
            {"u": form_data.username}
        )
        row = cur.fetchone()
        if not row or hash_password(form_data.password) != row[1]:
            raise HTTPException(401, "Invalid credentials")

        user_id, _, farmer_id = row
        payload = {
            "sub": form_data.username,
            "farmer_id": farmer_id,
            "exp": datetime.utcnow() + timedelta(hours=2)
        }
        token = jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
        return {"access_token": token, "token_type": "bearer"}

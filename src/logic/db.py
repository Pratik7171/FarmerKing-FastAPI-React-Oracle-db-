# src/logic/db.py
import oracledb

# TODO: put your real creds here (or read from env/.env)
DB_USER = "system"
DB_PASSWORD = "newpassword"
DB_DSN = "localhost:1521/XE"

pool = oracledb.create_pool(
    user=DB_USER,
    password=DB_PASSWORD,
    dsn=DB_DSN,
    min=1, max=5, increment=1
)

def get_conn():
    return pool.acquire()

def rows_to_dicts(cursor, rows):
    cols = [d[0].lower() for d in cursor.description]
    return [dict(zip(cols, r)) for r in rows]

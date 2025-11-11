import oracledb

try:
    connection = oracledb.connect(
        user="System",              # your Oracle username
        password="newpassword",    # your Oracle password
        dsn="localhost:1521/XEPDB1" # copy the same values as in SQL Developer
    )

    cursor = connection.cursor()
    cursor.execute("SELECT 'Connection Successful' FROM dual")

    for row in cursor:
        print(row)

    cursor.close()
    connection.close()

except Exception as e:
    print("Database connection failed:", e)

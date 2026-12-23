from sqlalchemy import text
from database import engine

try:
    with engine.connect() as connection:
        result = connection.execute(text("SELECT 1"))

        print("Neon database connected successfully!")
        print("Result:", result.scalar())

except Exception as e:
    print("Connection failed:", e)
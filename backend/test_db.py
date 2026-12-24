from sqlalchemy import text
from database import engine


def test_neon_connection():
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT 1")) == 1


if __name__ == "__main__":
    test_neon_connection()
    print("Neon connection verified")

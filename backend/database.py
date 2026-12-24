import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, make_url
from sqlalchemy.orm import sessionmaker, declarative_base

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL")

if not DATABASE_URL:
    raise ValueError("DATABASE_URL is not configured")

# Configure Psycopg 3 driver
if DATABASE_URL.startswith("postgresql://"):
    DATABASE_URL = DATABASE_URL.replace(
        "postgresql://",
        "postgresql+psycopg://",
        1
    )

url = make_url(DATABASE_URL)
if (url.drivername != "postgresql+psycopg" or not (url.host or "").endswith(".neon.tech")
        or url.query.get("sslmode") not in {"require", "verify-ca", "verify-full"}
        or set(url.query) & {"host", "hostaddr", "service"}):
    raise ValueError("Use a Neon PostgreSQL URL with TLS (sslmode=require or stricter)")

engine = create_engine(
    url, hide_parameters=True, pool_timeout=10, connect_args={"connect_timeout": 10},
    pool_pre_ping=True
)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def get_db():
    db = SessionLocal()

    try:
        yield db
    finally:
        db.close()
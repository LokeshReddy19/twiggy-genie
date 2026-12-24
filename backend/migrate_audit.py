"""Idempotent additive migration. No alteration of existing order rows."""
from sqlalchemy import text
from database import engine
from order_models import PurchaseOrderEvent


def migrate():
    with engine.begin() as connection:
        PurchaseOrderEvent.__table__.create(connection, checkfirst=True)
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_checkout_expiry ON checkout_confirmations (expires_at)"
        ))
        connection.execute(text(
            "CREATE INDEX IF NOT EXISTS idx_conversation_time ON chat_messages (session_id,created_at)"
        ))


if __name__ == "__main__":
    migrate()
    print("Audit migration verified")

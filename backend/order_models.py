from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
    text
)
from sqlalchemy.dialects.postgresql import JSONB

from models import Base


class CheckoutConfirmation(Base):

    __tablename__ = "checkout_confirmations"

    id = Column(String(100), primary_key=True)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False
    )

    cart_version = Column(Integer, nullable=False)

    snapshot_hash = Column(String(64), nullable=False)

    total_amount = Column(Numeric(12, 2), nullable=False)

    extra_required = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false")
    )

    first_confirmed = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false")
    )

    used = Column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("false")
    )

    expires_at = Column(DateTime(timezone=True), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    __table_args__ = (
        Index("idx_confirmations_user", "user_id"),
    )


class PurchaseOrder(Base):

    __tablename__ = "purchase_orders"

    id = Column(String(100), primary_key=True)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False
    )

    confirmation_id = Column(
        String(100),
        ForeignKey("checkout_confirmations.id"),
        nullable=False
    )

    items = Column(JSONB, nullable=False)

    delivery_address = Column(JSONB, nullable=False)

    total_amount = Column(Numeric(12, 2), nullable=False)

    delivery_eta = Column(Integer, nullable=False)

    status = Column(
        String(30),
        nullable=False,
        default="PLACED",
        server_default=text("'PLACED'")
    )

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now()
    )

    cancelled_at = Column(DateTime(timezone=True))

    __table_args__ = (
        UniqueConstraint("confirmation_id"),
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', "
            "'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')"
        ),
        Index("idx_purchase_orders_user", "user_id"),
    )


class PurchaseOrderEvent(Base):
    """History for the active purchase_orders schema, distinct from legacy orders."""
    __tablename__ = "purchase_order_events"
    order_id = Column(String(100), ForeignKey("purchase_orders.id"), primary_key=True)
    status = Column(String(30), primary_key=True)
    occurred_at = Column(DateTime(timezone=True), nullable=False)

import uuid

from sqlalchemy import (
    Column,
    String,
    Integer,
    Float,
    Boolean,
    Text,
    DateTime,
    Numeric,
    ForeignKey,
    UniqueConstraint,
    CheckConstraint,
    func
)

from sqlalchemy.dialects.postgresql import JSONB

from database import Base


def generate_id():
    return str(uuid.uuid4())

class User(Base):

    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=generate_id)

    name = Column(String(100), nullable=False)

    email = Column(
        String(255),
        unique=True,
        nullable=False,
        index=True
    )

    password_hash = Column(String(255), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class UserProfile(Base):

    __tablename__ = "user_profiles"

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        primary_key=True
    )

    city = Column(String(100), nullable=False)

    address = Column(Text, nullable=False)

    lat = Column(Float, nullable=False)

    lng = Column(Float, nullable=False)

    diet = Column(String(20), nullable=False, default="veg")

    allergens = Column(JSONB, nullable=False, default=list)

    budget = Column(Numeric(10, 2), nullable=False, default=500)

    __table_args__ = (
        CheckConstraint(
            "diet IN ('veg', 'nonveg', 'jain', 'eggetarian')"
        ),
        CheckConstraint("budget > 0"),
    )


class Restaurant(Base):

    __tablename__ = "restaurants"

    id = Column(String(20), primary_key=True)

    name = Column(String(255), nullable=False)

    city = Column(String(100), nullable=False, index=True)

    cuisine = Column(String(100), nullable=False)

    description = Column(Text)

    lat = Column(Float, nullable=False)

    lng = Column(Float, nullable=False)

    rating = Column(Float, nullable=False)

    open_hours = Column(String(50))

    is_open = Column(Boolean, nullable=False)

    price_band = Column(Integer)

class Dish(Base):

    __tablename__ = "dishes"

    id = Column(String(20), primary_key=True)

    restaurant_id = Column(
        String(20),
        ForeignKey("restaurants.id"),
        nullable=False,
        index=True
    )

    name = Column(String(255), nullable=False)

    veg_type = Column(String(20), nullable=False)

    jain_friendly = Column(Boolean, nullable=False)

    spice_level = Column(Integer, nullable=False)

    allergens = Column(JSONB, nullable=False, default=list)

    price = Column(Numeric(10, 2), nullable=False)

    prep_minutes = Column(Integer, nullable=False)

    rating = Column(Float, nullable=False)

    __table_args__ = (
        CheckConstraint("price >= 0"),
        CheckConstraint("prep_minutes > 0"),
        CheckConstraint("spice_level BETWEEN 0 AND 5"),
    )

class Cart(Base):

    __tablename__ = "carts"

    id = Column(String(36), primary_key=True, default=generate_id)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        unique=True
    )

    version = Column(Integer, nullable=False, default=1)

    budget_limit = Column(Numeric(10, 2))

    constraints = Column(
        JSONB,
        nullable=False,
        default=dict,
        server_default="{}"
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now()
    )


class CartItem(Base):

    __tablename__ = "cart_items"

    id = Column(String(36), primary_key=True, default=generate_id)

    cart_id = Column(
        String(36),
        ForeignKey("carts.id"),
        nullable=False,
        index=True
    )

    dish_id = Column(
        String(20),
        ForeignKey("dishes.id"),
        nullable=False
    )

    quantity = Column(Integer, nullable=False, default=1)

    __table_args__ = (
        UniqueConstraint("cart_id", "dish_id"),
        CheckConstraint("quantity > 0"),
    )


class OrderConfirmation(Base):

    __tablename__ = "order_confirmations"

    id = Column(String(36), primary_key=True, default=generate_id)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    cart_id = Column(
        String(36),
        ForeignKey("carts.id"),
        nullable=False
    )

    cart_version = Column(Integer, nullable=False)

    cart_snapshot = Column(JSONB, nullable=False)

    total_amount = Column(Numeric(10, 2), nullable=False)

    expires_at = Column(DateTime(timezone=True), nullable=False)

    is_used = Column(Boolean, nullable=False, default=False)

    requires_extra_confirmation = Column(
        Boolean,
        nullable=False,
        default=False
    )

    extra_confirmed_at = Column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class Order(Base):

    __tablename__ = "orders"

    id = Column(String(36), primary_key=True, default=generate_id)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    confirmation_id = Column(
        String(36),
        ForeignKey("order_confirmations.id"),
        nullable=False,
        unique=True
    )

    total_amount = Column(Numeric(10, 2), nullable=False)

    delivery_address = Column(Text, nullable=False)

    estimated_delivery_minutes = Column(Integer, nullable=False)

    status = Column(String(30), nullable=False, default="PLACED")

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('PLACED', 'ACCEPTED', 'PREPARING', "
            "'OUT_FOR_DELIVERY', 'DELIVERED', 'CANCELLED')"
        ),
    )


class OrderItem(Base):

    __tablename__ = "order_items"

    id = Column(String(36), primary_key=True, default=generate_id)

    order_id = Column(
        String(36),
        ForeignKey("orders.id"),
        nullable=False,
        index=True
    )

    dish_id = Column(
        String(20),
        ForeignKey("dishes.id"),
        nullable=False
    )

    dish_name = Column(String(255), nullable=False)

    quantity = Column(Integer, nullable=False)

    unit_price = Column(Numeric(10, 2), nullable=False)

    __table_args__ = (
        CheckConstraint("quantity > 0"),
        CheckConstraint("unit_price >= 0"),
    )

class OrderStatusHistory(Base):

    __tablename__ = "order_status_history"

    id = Column(String(36), primary_key=True, default=generate_id)

    order_id = Column(
        String(36),
        ForeignKey("orders.id"),
        nullable=False,
        index=True
    )

    status = Column(String(30), nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class ChatSession(Base):

    __tablename__ = "chat_sessions"

    id = Column(String(36), primary_key=True, default=generate_id)

    user_id = Column(
        String(36),
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    title = Column(String(255), default="New conversation")

    state = Column(JSONB, nullable=False, default=dict)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

class ChatMessage(Base):

    __tablename__ = "chat_messages"

    id = Column(String(36), primary_key=True, default=generate_id)

    session_id = Column(
        String(36),
        ForeignKey("chat_sessions.id"),
        nullable=False,
        index=True
    )

    role = Column(String(20), nullable=False)

    content = Column(Text, nullable=False)

    tool_calls = Column(JSONB, nullable=False, default=list)

    created_at = Column(
        DateTime(timezone=True),
        server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(
            "role IN ('user', 'assistant', 'tool', 'system')"
        ),
    )



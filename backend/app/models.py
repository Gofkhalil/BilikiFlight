import uuid
from datetime import datetime, timezone
from sqlalchemy import String, Text, Boolean, DateTime, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship
from .db import Base


def uid():
    return str(uuid.uuid4())


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(140), default="")
    phone: Mapped[str] = mapped_column(String(40), default="")
    birth_date: Mapped[str] = mapped_column(String(12), default="")
    gender: Mapped[str] = mapped_column(String(16), default="")
    nationality: Mapped[str] = mapped_column(String(60), default="")
    home_airport: Mapped[str] = mapped_column(String(8), default="")
    preferences_json: Mapped[str] = mapped_column(Text, default="{}")
    stripe_customer_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    travelers = relationship(
        "Traveler", back_populates="user", cascade="all,delete-orphan"
    )


class Traveler(Base):
    __tablename__ = "travelers"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    given_name: Mapped[str] = mapped_column(String(100))
    family_name: Mapped[str] = mapped_column(String(100))
    born_on: Mapped[str] = mapped_column(String(10))
    gender: Mapped[str] = mapped_column(String(12))
    email: Mapped[str] = mapped_column(String(320))
    phone_number: Mapped[str] = mapped_column(String(40))
    passport_country: Mapped[str] = mapped_column(String(3), default="")
    passport_encrypted: Mapped[str] = mapped_column(Text, default="")
    user = relationship("User", back_populates="travelers")


class Consent(Base):
    __tablename__ = "consents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    contract_version: Mapped[str] = mapped_column(String(16), default="1.0")
    allow_search: Mapped[bool] = mapped_column(Boolean, default=True)
    allow_book: Mapped[bool] = mapped_column(Boolean, default=False)
    allow_saved_payment: Mapped[bool] = mapped_column(Boolean, default=False)
    payment_limit_minor: Mapped[int] = mapped_column(Integer, default=0)
    payment_currency: Mapped[str] = mapped_column(String(3), default="EUR")
    accepted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


class Conversation(Base):
    __tablename__ = "conversations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(150), default="Nouvelle conversation")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Message(Base):
    __tablename__ = "messages"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), index=True
    )
    role: Mapped[str] = mapped_column(String(14))
    content: Mapped[str] = mapped_column(Text)
    cards_json: Mapped[str] = mapped_column(Text, default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class FlightOffer(Base):
    __tablename__ = "flight_offers"
    id: Mapped[str] = mapped_column(String(100), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    offer_request_id: Mapped[str] = mapped_column(String(100))
    amount: Mapped[str] = mapped_column(String(30))
    currency: Mapped[str] = mapped_column(String(3))
    payload_json: Mapped[str] = mapped_column(Text)
    passengers_json: Mapped[str] = mapped_column(Text, default="[]")
    expires_at: Mapped[str] = mapped_column(String(40), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Booking(Base):
    __tablename__ = "bookings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    offer_id: Mapped[str] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(32), default="awaiting_payment")
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    passengers_json: Mapped[str] = mapped_column(Text)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )
    duffel_order_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    booking_reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(100))
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StripeEvent(Base):
    __tablename__ = "stripe_events"
    event_id: Mapped[str] = mapped_column(String(120), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StaySearchResult(Base):
    """A result must be owned by the authenticated user to fetch its rates."""

    __tablename__ = "stay_search_results"
    id: Mapped[str] = mapped_column(String(110), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    summary_json: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StayRate(Base):
    __tablename__ = "stay_rates"
    id: Mapped[str] = mapped_column(String(110), primary_key=True)
    search_result_id: Mapped[str] = mapped_column(ForeignKey("stay_search_results.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    room_name: Mapped[str] = mapped_column(String(180), default="Chambre")
    amount: Mapped[str] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(3))
    payment_type: Mapped[str] = mapped_column(String(32), default="")
    details_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StayQuote(Base):
    __tablename__ = "stay_quotes"
    id: Mapped[str] = mapped_column(String(110), primary_key=True)
    rate_id: Mapped[str] = mapped_column(ForeignKey("stay_rates.id"))
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    amount: Mapped[str] = mapped_column(String(32))
    currency: Mapped[str] = mapped_column(String(3))
    expires_at: Mapped[str] = mapped_column(String(48), default="")
    summary_json: Mapped[str] = mapped_column(Text, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class StayBooking(Base):
    __tablename__ = "stay_bookings"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    quote_id: Mapped[str] = mapped_column(ForeignKey("stay_quotes.id"))
    status: Mapped[str] = mapped_column(String(32), default="awaiting_payment")
    amount_minor: Mapped[int] = mapped_column(Integer)
    currency: Mapped[str] = mapped_column(String(3))
    guests_json: Mapped[str] = mapped_column(Text)
    stripe_payment_intent_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True
    )
    duffel_stay_booking_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True
    )
    booking_reference: Mapped[str | None] = mapped_column(String(60), nullable=True)
    failure_reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class TripPlan(Base):
    __tablename__ = "trip_plans"
    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id"), primary_key=True
    )
    criteria: Mapped[str] = mapped_column(Text, default="{}")
    inventory: Mapped[str] = mapped_column(Text, default='{"flights":[],"hotels":[]}')
    selection: Mapped[str] = mapped_column(Text, default="{}")
    revision: Mapped[int] = mapped_column(Integer, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=now, onupdate=now
    )
    __mapper_args__ = {"version_id_col": revision}


class CheckoutClaim(Base):
    """One local checkout per priced offer/quote, even after a dropped response."""

    __tablename__ = "checkout_claims"
    key: Mapped[str] = mapped_column(String(180), primary_key=True)
    booking_id: Mapped[str] = mapped_column(String(36), unique=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)


class AccountToken(Base):
    __tablename__ = "account_tokens"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class SessionVersion(Base):
    __tablename__ = "session_versions"
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), primary_key=True)
    version: Mapped[int] = mapped_column(Integer, default=0)

from alembic import op
import sqlalchemy as sa

revision = "001_v2"
down_revision = None


def upgrade():
    existing = set(sa.inspect(op.get_bind()).get_table_names())
    if "stripe_events" not in existing:
        op.create_table(
            "stripe_events",
            sa.Column("event_id", sa.String(length=120), nullable=False),
            sa.Column("processed_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("event_id"),
        )
    if "users" not in existing:
        op.create_table(
            "users",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("password_hash", sa.String(length=255), nullable=False),
            sa.Column("full_name", sa.String(length=140), nullable=False),
            sa.Column("phone", sa.String(length=40), nullable=False),
            sa.Column("birth_date", sa.String(length=12), nullable=False),
            sa.Column("gender", sa.String(length=16), nullable=False),
            sa.Column("nationality", sa.String(length=60), nullable=False),
            sa.Column("home_airport", sa.String(length=8), nullable=False),
            sa.Column("preferences_json", sa.Text(), nullable=False),
            sa.Column("stripe_customer_id", sa.String(length=80), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.PrimaryKeyConstraint("id"),
        )
    if "users" not in existing:
        op.create_index(op.f("ix_users_email"), "users", ["email"], unique=True)
    if "audit_logs" not in existing:
        op.create_table(
            "audit_logs",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=True),
            sa.Column("action", sa.String(length=100), nullable=False),
            sa.Column("details_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "bookings" not in existing:
        op.create_table(
            "bookings",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("offer_id", sa.String(length=100), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("amount_minor", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column("passengers_json", sa.Text(), nullable=False),
            sa.Column("stripe_payment_intent_id", sa.String(length=100), nullable=True),
            sa.Column("duffel_order_id", sa.String(length=100), nullable=True),
            sa.Column("booking_reference", sa.String(length=60), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=False),
            sa.Column("approved_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("stripe_payment_intent_id"),
        )
    if "bookings" not in existing:
        op.create_index(
            op.f("ix_bookings_user_id"), "bookings", ["user_id"], unique=False
        )
    if "consents" not in existing:
        op.create_table(
            "consents",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("contract_version", sa.String(length=16), nullable=False),
            sa.Column("allow_search", sa.Boolean(), nullable=False),
            sa.Column("allow_book", sa.Boolean(), nullable=False),
            sa.Column("allow_saved_payment", sa.Boolean(), nullable=False),
            sa.Column("payment_limit_minor", sa.Integer(), nullable=False),
            sa.Column("payment_currency", sa.String(length=3), nullable=False),
            sa.Column("accepted_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "consents" not in existing:
        op.create_index(
            op.f("ix_consents_user_id"), "consents", ["user_id"], unique=False
        )
    if "conversations" not in existing:
        op.create_table(
            "conversations",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("title", sa.String(length=150), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "conversations" not in existing:
        op.create_index(
            op.f("ix_conversations_user_id"), "conversations", ["user_id"], unique=False
        )
    if "flight_offers" not in existing:
        op.create_table(
            "flight_offers",
            sa.Column("id", sa.String(length=100), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("offer_request_id", sa.String(length=100), nullable=False),
            sa.Column("amount", sa.String(length=30), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column("payload_json", sa.Text(), nullable=False),
            sa.Column("passengers_json", sa.Text(), nullable=False),
            sa.Column("expires_at", sa.String(length=40), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "flight_offers" not in existing:
        op.create_index(
            op.f("ix_flight_offers_user_id"), "flight_offers", ["user_id"], unique=False
        )
    if "stay_search_results" not in existing:
        op.create_table(
            "stay_search_results",
            sa.Column("id", sa.String(length=110), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("summary_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "stay_search_results" not in existing:
        op.create_index(
            op.f("ix_stay_search_results_user_id"),
            "stay_search_results",
            ["user_id"],
            unique=False,
        )
    if "travelers" not in existing:
        op.create_table(
            "travelers",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("given_name", sa.String(length=100), nullable=False),
            sa.Column("family_name", sa.String(length=100), nullable=False),
            sa.Column("born_on", sa.String(length=10), nullable=False),
            sa.Column("gender", sa.String(length=12), nullable=False),
            sa.Column("email", sa.String(length=320), nullable=False),
            sa.Column("phone_number", sa.String(length=40), nullable=False),
            sa.Column("passport_country", sa.String(length=3), nullable=False),
            sa.Column("passport_encrypted", sa.Text(), nullable=False),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "travelers" not in existing:
        op.create_index(
            op.f("ix_travelers_user_id"), "travelers", ["user_id"], unique=False
        )
    if "messages" not in existing:
        op.create_table(
            "messages",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("conversation_id", sa.String(length=36), nullable=False),
            sa.Column("role", sa.String(length=14), nullable=False),
            sa.Column("content", sa.Text(), nullable=False),
            sa.Column("cards_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["conversation_id"], ["conversations.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "messages" not in existing:
        op.create_index(
            op.f("ix_messages_conversation_id"),
            "messages",
            ["conversation_id"],
            unique=False,
        )
    if "stay_rates" not in existing:
        op.create_table(
            "stay_rates",
            sa.Column("id", sa.String(length=110), nullable=False),
            sa.Column("search_result_id", sa.String(length=110), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("room_name", sa.String(length=180), nullable=False),
            sa.Column("amount", sa.String(length=32), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column("payment_type", sa.String(length=32), nullable=False),
            sa.Column("details_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["search_result_id"], ["stay_search_results.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "stay_rates" not in existing:
        op.create_index(
            op.f("ix_stay_rates_user_id"), "stay_rates", ["user_id"], unique=False
        )
    if "stay_quotes" not in existing:
        op.create_table(
            "stay_quotes",
            sa.Column("id", sa.String(length=110), nullable=False),
            sa.Column("rate_id", sa.String(length=110), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("amount", sa.String(length=32), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column("expires_at", sa.String(length=48), nullable=False),
            sa.Column("summary_json", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["rate_id"], ["stay_rates.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    if "stay_quotes" not in existing:
        op.create_index(
            op.f("ix_stay_quotes_user_id"), "stay_quotes", ["user_id"], unique=False
        )
    if "stay_bookings" not in existing:
        op.create_table(
            "stay_bookings",
            sa.Column("id", sa.String(length=36), nullable=False),
            sa.Column("user_id", sa.String(length=36), nullable=False),
            sa.Column("quote_id", sa.String(length=110), nullable=False),
            sa.Column("status", sa.String(length=32), nullable=False),
            sa.Column("amount_minor", sa.Integer(), nullable=False),
            sa.Column("currency", sa.String(length=3), nullable=False),
            sa.Column("guests_json", sa.Text(), nullable=False),
            sa.Column("stripe_payment_intent_id", sa.String(length=100), nullable=True),
            sa.Column("duffel_stay_booking_id", sa.String(length=100), nullable=True),
            sa.Column("booking_reference", sa.String(length=60), nullable=True),
            sa.Column("failure_reason", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.ForeignKeyConstraint(["quote_id"], ["stay_quotes.id"]),
            sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
            sa.PrimaryKeyConstraint("id"),
            sa.UniqueConstraint("stripe_payment_intent_id"),
        )
    if "stay_bookings" not in existing:
        op.create_index(
            op.f("ix_stay_bookings_user_id"), "stay_bookings", ["user_id"], unique=False
        )


def downgrade():
    raise RuntimeError("Restaurer une sauvegarde pour revenir à la v2.")

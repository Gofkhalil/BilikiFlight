from alembic import op
import sqlalchemy as sa

revision = "002_planner"
down_revision = "001_v2"


def upgrade():
    op.create_table(
        "trip_plans",
        sa.Column(
            "conversation_id",
            sa.String(36),
            sa.ForeignKey("conversations.id"),
            primary_key=True,
        ),
        sa.Column("criteria", sa.Text(), nullable=False),
        sa.Column("inventory", sa.Text(), nullable=False),
        sa.Column("selection", sa.Text(), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "checkout_claims",
        sa.Column("key", sa.String(180), primary_key=True),
        sa.Column("booking_id", sa.String(36), nullable=False, unique=True),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
    )
    op.create_table(
        "account_tokens",
        sa.Column("digest", sa.String(64), primary_key=True),
        sa.Column(
            "user_id",
            sa.String(36),
            sa.ForeignKey("users.id"),
            nullable=False,
            index=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used", sa.Boolean(), nullable=False),
    )
    op.create_table(
        "session_versions",
        sa.Column(
            "user_id", sa.String(36), sa.ForeignKey("users.id"), primary_key=True
        ),
        sa.Column("version", sa.Integer(), nullable=False),
    )


def downgrade():
    for table in (
        "session_versions",
        "account_tokens",
        "checkout_claims",
        "trip_plans",
    ):
        op.drop_table(table)

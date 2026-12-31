"""Inventory transaction ledger and product price history."""
from alembic import op
import sqlalchemy as sa
revision = "0003_inventory"
down_revision = "0002_catalogue"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("products", sa.Column("current_sell_paise", sa.Integer(), nullable=True))
    op.create_table("stock_transactions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("idempotency_key", sa.String(100), nullable=False, unique=True),
        sa.Column("request_hash", sa.String(64), nullable=False),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(100), nullable=False),
        sa.Column("response_json", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False))
    op.execute("ALTER TABLE stock_movements ADD COLUMN transaction_id INTEGER REFERENCES stock_transactions(id)")
    for name in ("balance_after", "cost_paise", "sell_paise", "cost_total_paise", "sales_total_paise"):
        op.add_column("stock_movements", sa.Column(name, sa.Integer(), nullable=True))
    op.create_index("ix_stock_movements_transaction_id", "stock_movements", ["transaction_id"])
    op.create_table("price_history",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("product_id", sa.Integer(), sa.ForeignKey("products.id"), nullable=False),
        sa.Column("old_sell_paise", sa.Integer(), nullable=True),
        sa.Column("new_sell_paise", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.current_timestamp(), nullable=False))
    op.create_index("ix_price_history_product_id","price_history",["product_id"])

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; restore a backup instead")

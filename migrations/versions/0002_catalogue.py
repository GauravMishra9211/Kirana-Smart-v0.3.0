"""Frozen Day 2 catalogue schema."""
from alembic import op
from migrations.legacy_schema import Base
revision = "0002_catalogue"
down_revision = None
branch_labels = None
depends_on = None

def upgrade():
    Base.metadata.create_all(op.get_bind())

def downgrade():
    raise RuntimeError("Destructive downgrade disabled; restore a backup instead")

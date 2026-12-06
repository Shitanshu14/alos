"""Persist the requested video language for chapter retries."""
from alembic import op
import sqlalchemy as sa

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = sa.inspect(op.get_bind()).get_columns("chapters")
    if not any(column["name"] == "video_language" for column in columns):
        op.add_column("chapters", sa.Column("video_language", sa.String(16), nullable=False, server_default="auto"))


def downgrade() -> None:
    with op.batch_alter_table("chapters") as batch:
        batch.drop_column("video_language")

"""Create the owner-only SecureShare-Lite schema in an empty database."""
from alembic import op
import sqlalchemy as sa

revision = "0001_lite"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("users",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("username", sa.String(64), unique=True, nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("kem_public_key", sa.LargeBinary(), nullable=False),
        sa.Column("encrypted_kem_private_key", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    op.create_table("files",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner_id", sa.Uuid(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("filename", sa.String(120), nullable=False),
        sa.Column("original_size", sa.Integer(), nullable=False),
        sa.Column("encryption_nonce", sa.LargeBinary(), nullable=False),
        sa.Column("kem_capsule", sa.LargeBinary(), nullable=False),
        sa.Column("wrapped_dek", sa.LargeBinary(), nullable=False),
        sa.Column("ciphertext_sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(12), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("original_size >= 0"),
        sa.CheckConstraint("status IN ('UPLOADING', 'COMPLETED', 'FAILED')"))
    op.create_index("ix_files_owner_id", "files", ["owner_id"])
    op.create_table("file_chunks",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("file_id", sa.Uuid(), sa.ForeignKey("files.id"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("cid", sa.String(128), nullable=False),
        sa.Column("pin_id", sa.String(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.UniqueConstraint("file_id", "position"),
        sa.CheckConstraint("position >= 0 AND size > 0"))


def downgrade():
    raise RuntimeError("This initial migration has no destructive downgrade.")

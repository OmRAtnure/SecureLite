from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str]
    kem_public_key: Mapped[bytes]
    encrypted_kem_private_key: Mapped[bytes]
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class File(Base):
    __tablename__ = "files"
    __table_args__ = (
        CheckConstraint("original_size >= 0"),
        CheckConstraint("status IN ('UPLOADING', 'COMPLETED', 'FAILED')"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True)
    owner_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    filename: Mapped[str] = mapped_column(String(120))
    original_size: Mapped[int]
    encryption_nonce: Mapped[bytes]
    kem_capsule: Mapped[bytes]
    wrapped_dek: Mapped[bytes]
    ciphertext_sha256: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(12))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FileChunk(Base):
    __tablename__ = "file_chunks"
    __table_args__ = (
        UniqueConstraint("file_id", "position"),
        CheckConstraint("position >= 0 AND size > 0"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    file_id: Mapped[UUID] = mapped_column(ForeignKey("files.id"))
    position: Mapped[int]
    cid: Mapped[str] = mapped_column(String(128))
    pin_id: Mapped[str]
    size: Mapped[int]
    sha256: Mapped[str] = mapped_column(String(64))

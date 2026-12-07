import hashlib
import os
import re
from tempfile import TemporaryFile
from typing import Annotated
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from starlette.background import BackgroundTask

from . import crypto
from .auth import Actor, DB
from .config import custody_key, sizes
from .models import File, FileChunk
from .schemas import FileView
from .storage import Pinata, StorageError

router = APIRouter(prefix="/api/v1/files", tags=["Files"])


def storage():
    with httpx.Client(timeout=httpx.Timeout(45, connect=8)) as client:
        yield Pinata(client)


Store = Annotated[Pinata, Depends(storage)]


def safe_name(name):
    leaf = (name or "").replace("\\", "/").rsplit("/", 1)[-1]
    return re.sub(r"[^\w .()-]", "_", leaf)[:120].strip(". ") or "download.bin"


@router.post("/upload", response_model=FileView, status_code=201)
def upload(file: UploadFile, db: DB, user: Actor, store: Store):
    limit, chunk_size = sizes()
    if file.size is not None and file.size > limit:
        raise HTTPException(413, "File too large")
    file_id = uuid4()
    nonce, dek = os.urandom(12), os.urandom(32)
    filename = safe_name(file.filename)
    with TemporaryFile() as encrypted:
        try:
            size, checksum = crypto.encrypt_stream(file.file, encrypted, dek, nonce,
                crypto.context("file", file_id, user.id, filename), limit)
        except OverflowError:
            raise HTTPException(413, "File too large") from None
        capsule, wrapped = crypto.wrap_key(user.kem_public_key, dek, crypto.context("dek", file_id, user.id))
        record = File(id=file_id, owner_id=user.id, filename=filename, original_size=size,
                      encryption_nonce=nonce, kem_capsule=capsule, wrapped_dek=wrapped,
                      ciphertext_sha256=checksum, status="UPLOADING")
        db.add(record)
        db.commit()
        try:
            position = 0
            while data := encrypted.read(chunk_size):
                checksum = crypto.digest(data)
                cid, pin_id = store.upload(data, file_id, position)
                db.add(FileChunk(file_id=file_id, position=position, size=len(data), sha256=checksum,
                                 cid=cid, pin_id=pin_id))
                # Preserve known pin IDs even if a later chunk fails.
                db.commit()
                position += 1
            record.status = "COMPLETED"
            db.commit()
        except Exception:
            db.rollback()
            # A lost acknowledgement can follow a successful final commit.
            db.refresh(record)
            if record.status != "COMPLETED":
                record.status = "FAILED"
                db.commit()
                raise HTTPException(503, {"file_id": str(file_id), "reason": "Upload incomplete"}) from None
        return record


@router.get("", response_model=list[FileView])
def list_files(db: DB, user: Actor, limit: Annotated[int, Query(ge=1, le=200)] = 50,
               offset: Annotated[int, Query(ge=0)] = 0):
    return db.scalars(select(File).where(File.owner_id == user.id)
                      .order_by(File.created_at.desc(), File.id).limit(limit).offset(offset)).all()


def owned_file(db, file_id, user):
    record = db.scalar(select(File).where(File.id == file_id, File.owner_id == user.id))
    if record is None:
        raise HTTPException(404, "File unavailable")
    return record


@router.get("/{file_id}", response_model=FileView)
def detail(file_id: UUID, db: DB, user: Actor):
    return owned_file(db, file_id, user)


def reconstruct(db, record, store, target):
    query = select(FileChunk).where(FileChunk.file_id == record.id).order_by(FileChunk.position)
    checksum = hashlib.sha256()
    total = 0
    expected = record.original_size + 16  # GCM appends a 16-byte authentication tag.
    for position, chunk in enumerate(db.scalars(query)):
        if chunk.position != position or not 0 < chunk.size <= min(64 * 1048576, expected - total):
            raise crypto.IntegrityError("Invalid chunk metadata")
        data = store.read(chunk.cid, chunk.size)
        if len(data) != chunk.size or crypto.digest(data) != chunk.sha256:
            raise crypto.IntegrityError("Invalid chunk")
        checksum.update(data)
        target.write(data)
        total += len(data)
    if total != expected or checksum.hexdigest() != record.ciphertext_sha256:
        raise crypto.IntegrityError("Incomplete or damaged ciphertext")


@router.get("/{file_id}/download", response_class=StreamingResponse,
            responses={200: {"content": {"application/octet-stream": {"schema": {"type": "string", "format": "binary"}}}}})
def download(file_id: UUID, db: DB, user: Actor, store: Store):
    record = owned_file(db, file_id, user)
    if record.status != "COMPLETED":
        raise HTTPException(409, "File is incomplete")
    plain = TemporaryFile()
    try:
        with TemporaryFile() as encrypted:
            reconstruct(db, record, store, encrypted)
            private = crypto.unseal(custody_key(), user.encrypted_kem_private_key, crypto.context("private", user.id))
            dek = crypto.unwrap_key(private, record.kem_capsule, record.wrapped_dek, crypto.context("dek", file_id, user.id))
            crypto.decrypt_stream(encrypted, plain, dek, record.encryption_nonce,
                                  crypto.context("file", file_id, user.id, record.filename))
    except Exception as error:
        plain.close()
        if isinstance(error, StorageError):
            raise HTTPException(503, "Encrypted chunk unavailable") from None
        if isinstance(error, ValueError):
            raise HTTPException(409, "File verification failed") from None
        raise

    def blocks():
        try:
            while block := plain.read(crypto.BLOCK):
                yield block
        finally:
            plain.close()

    return StreamingResponse(blocks(), media_type="application/octet-stream", background=BackgroundTask(plain.close),
                             headers={"Content-Disposition": "attachment; filename*=UTF-8''" + quote(record.filename, safe=""),
                                      "Cache-Control": "no-store", "Content-Length": str(record.original_size)})

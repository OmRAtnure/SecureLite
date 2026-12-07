import base64
import hashlib
import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from backend import crypto, files
from backend.database import session
from backend.main import app
from backend.models import Base, File, FileChunk, User
from backend.storage import StorageError

API = "/api/v1"


class MemoryStorage:
    def __init__(self):
        self.content = {}
        self.fail_at = None

    def upload(self, data, file_id, position):
        if position == self.fail_at:
            raise StorageError("Simulated outage")
        cid = crypto.digest(data)
        self.content[cid] = data
        return cid, str(uuid4())

    def read(self, cid, size):
        if cid not in self.content:
            raise StorageError("Simulated unavailable chunk")
        return self.content[cid]


@pytest.fixture
def local(monkeypatch):
    # Only this test dependency uses an in-memory SQL dialect.
    engine = create_engine("sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False})
    event.listen(engine, "connect", lambda conn, _: conn.execute("PRAGMA foreign_keys=ON"))
    Base.metadata.create_all(engine)
    monkeypatch.setenv("KEY_PROTECTION_KEY", base64.b64encode(os.urandom(32)).decode())
    monkeypatch.setenv("JWT_SECRET_KEY", os.urandom(40).hex())
    monkeypatch.setenv("CHUNK_SIZE_MB", "1")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "3")
    store = MemoryStorage()

    def test_session():
        with Session(engine, expire_on_commit=False) as db:
            yield db

    app.dependency_overrides[session] = test_session
    app.dependency_overrides[files.storage] = lambda: store
    try:
        with TestClient(app) as client:
            yield client, engine, store
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def register_and_login(client, username):
    credentials = {"username": username, "password": uuid4().hex}
    response = client.post(API + "/auth/register", json=credentials)
    assert response.status_code == 201
    response = client.post(API + "/auth/login", data=credentials)
    assert response.status_code == 200
    return {"Authorization": "Bearer " + response.json()["access_token"]}


def put(client, headers, data):
    return client.post(API + "/files/upload", headers=headers,
                       files={"file": ("../demo.bin", data, "application/octet-stream")})


def test_registration_login_and_jwt(local):
    client, engine, _ = local
    credentials = {"username": "Student", "password": uuid4().hex}
    response = client.post(API + "/auth/register", json=credentials)
    assert response.status_code == 201 and set(response.json()) == {"id", "username"}
    assert response.json()["username"] == "student"
    assert client.post(API + "/auth/register", json={**credentials, "username": "STUDENT"}).status_code == 409
    assert client.post(API + "/auth/register", json={**credentials, "password": "short"}).status_code == 422
    assert client.post(API + "/auth/login", data={**credentials, "password": "incorrect"}).status_code == 401
    token = client.post(API + "/auth/login", data=credentials).json()["access_token"]
    assert client.get(API + "/auth/me", headers={"Authorization": "Bearer " + token}).json() == response.json()
    assert client.get(API + "/auth/me", headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.get(API + "/files").status_code == 401
    with Session(engine) as db:
        user = db.scalar(select(User))
        assert user.password_hash.startswith("$argon2id$")
        assert len(user.encrypted_kem_private_key) == crypto.kem.SECRET_KEY_SIZE + 28


@pytest.mark.parametrize("size", [0, 240, 2 * 1048576 + 47])
def test_completed_roundtrip_and_owner_access(local, size):
    client, engine, store = local
    owner = register_and_login(client, "owner")
    other = register_and_login(client, "other")
    data = os.urandom(size)
    uploaded = put(client, owner, data)
    assert uploaded.status_code == 201
    record = uploaded.json()
    assert (record["filename"], record["original_size"], record["status"]) == ("demo.bin", size, "COMPLETED")
    path = API + "/files/" + record["id"]
    assert client.get(API + "/files", headers=owner).json() == [record]
    assert client.get(path, headers=owner).json() == record
    assert client.get(API + "/files", headers=other).json() == []
    for endpoint in (path, path + "/download"):
        assert client.get(endpoint, headers=other).status_code == 404
    with Session(engine) as db:
        chunks = db.scalars(select(FileChunk).order_by(FileChunk.position)).all()
        assert [c.position for c in chunks] == list(range((size + 16 + 1048575) // 1048576))
        assert all(c.size == 1048576 for c in chunks[:-1])
        assert all(c.pin_id and crypto.digest(store.content[c.cid]) == c.sha256 for c in chunks)
        encrypted = b"".join(store.content[c.cid] for c in chunks)
        assert len(encrypted) == size + 16 and encrypted != data
        assert crypto.digest(encrypted) == db.get(File, UUID(record["id"])).ciphertext_sha256
    download = client.get(path + "/download", headers=owner)
    assert download.status_code == 200 and hashlib.sha256(download.content).digest() == hashlib.sha256(data).digest()


@pytest.mark.parametrize("damage,expected", [("bytes", 409), ("short", 409), ("missing", 503),
    ("position", 409), ("row", 409), ("checksum", 409), ("gcm", 409), ("wrapped", 409)])
def test_damaged_file_rejected_before_response(local, damage, expected):
    client, engine, store = local
    owner = register_and_login(client, "owner")
    data = b"dummy content that must never leak"
    file_id = put(client, owner, data).json()["id"]
    with Session(engine) as db:
        record = db.get(File, UUID(file_id))
        row = db.scalar(select(FileChunk))
        if damage == "bytes":
            store.content[row.cid] = bytes(row.size)
        elif damage == "short":
            store.content[row.cid] = b""
        elif damage == "missing":
            del store.content[row.cid]
        elif damage == "position":
            row.position = 1
        elif damage == "row":
            db.delete(row)
        elif damage == "checksum":
            record.ciphertext_sha256 = "0" * 64
        elif damage == "gcm":
            # Leave the ciphertext and both checksums intact. Only GCM can detect this.
            record.encryption_nonce = os.urandom(12)
        elif damage == "wrapped":
            record.wrapped_dek = os.urandom(len(record.wrapped_dek))
        db.commit()
    response = client.get(API + "/files/" + file_id + "/download", headers=owner)
    assert response.status_code == expected
    assert data not in response.content and response.headers["content-type"] == "application/json"


def test_partial_upload_and_retry(local):
    client, engine, store = local
    owner = register_and_login(client, "owner")
    store.fail_at = 1
    data = bytes(1048576)
    response = put(client, owner, data)
    assert response.status_code == 503
    path = API + "/files/" + response.json()["detail"]["file_id"]
    assert client.get(path, headers=owner).json()["status"] == "FAILED"
    assert client.get(path + "/download", headers=owner).status_code == 409
    with Session(engine) as db:
        assert len(db.scalars(select(FileChunk)).all()) == 1
    store.fail_at = None
    assert put(client, owner, data).status_code == 201
    assert put(client, owner, bytes(3 * 1048576 + 1)).status_code == 413


def test_health_and_route_surface(local):
    client, _, _ = local
    assert client.get("/health").json() == {"status": "alive"}
    assert set(client.get("/openapi.json").json()["paths"]) == {
        "/health", "/ready", API + "/auth/register", API + "/auth/login", API + "/auth/me",
        API + "/files/upload", API + "/files", API + "/files/{file_id}", API + "/files/{file_id}/download"}


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_PINATA") != "1", reason="uploads fresh dummy chunks to Pinata")
def test_real_pinata_with_local_metadata(local, monkeypatch):
    client, engine, _ = local
    del app.dependency_overrides[files.storage]
    monkeypatch.setenv("CHUNK_SIZE_MB", "5")
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "100")
    owner = register_and_login(client, "review")
    data = os.urandom(5 * 1048576 + 17)
    response = put(client, owner, data)
    assert response.status_code == 201
    with Session(engine) as db:
        chunks = db.scalars(select(FileChunk).order_by(FileChunk.position)).all()
        assert [chunk.size for chunk in chunks] == [5 * 1048576, 33]
        assert all(chunk.pin_id and chunk.cid for chunk in chunks)
    download = client.get(API + "/files/" + response.json()["id"] + "/download", headers=owner)
    assert download.status_code == 200
    assert hashlib.sha256(download.content).digest() == hashlib.sha256(data).digest()

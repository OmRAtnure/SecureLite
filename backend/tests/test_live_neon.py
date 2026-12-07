"""Opt-in full round trip on a migrated Lite database, retaining only fresh dummy rows and pins."""
import hashlib
import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.config import sizes
from backend.database import engine, require_lite_schema
from backend.main import app
from backend.models import FileChunk


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_NEON") != "1", reason="needs a verified and migrated Lite Neon target")
def test_live_neon_pinata_api():
    with TestClient(app) as client:
        assert client.get("/ready").status_code == 200
        credentials = {"username": "demo_" + uuid4().hex, "password": uuid4().hex}
        assert client.post("/api/v1/auth/register", json=credentials).status_code == 201
        assert client.post("/api/v1/auth/register", json=credentials).status_code == 409
        assert client.post("/api/v1/auth/login", data={**credentials, "password": "incorrect"}).status_code == 401
        login = client.post("/api/v1/auth/login", data=credentials)
        assert login.status_code == 200
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        assert client.get("/api/v1/auth/me", headers=headers).json()["username"] == credentials["username"]
        chunk_size = sizes()[1]
        for size in (100, chunk_size + 31):
            original = os.urandom(size)
            uploaded = client.post("/api/v1/files/upload", headers=headers,
                                   files={"file": ("lite-demo.bin", original)})
            assert uploaded.status_code == 201
            file_id = uploaded.json()["id"]
            assert client.get(f"/api/v1/files/{file_id}", headers=headers).json()["status"] == "COMPLETED"
            with Session(engine()) as db:
                require_lite_schema(db)
                chunks = db.scalars(select(FileChunk).where(FileChunk.file_id == UUID(file_id))
                                    .order_by(FileChunk.position)).all()
                assert [row.position for row in chunks] == list(range((size + 15) // chunk_size + 1))
                assert all(row.cid and row.pin_id and len(row.sha256) == 64 for row in chunks)
                assert sum(row.size for row in chunks) == size + 16
            response = client.get(f"/api/v1/files/{file_id}/download", headers=headers)
            assert response.status_code == 200
            assert hashlib.sha256(response.content).digest() == hashlib.sha256(original).digest()
        assert len(client.get("/api/v1/files", headers=headers).json()) == 2
        download_path = f"/api/v1/files/{file_id}/download"
        assert client.get(download_path).status_code == 401
        other = {"username": "demo_" + uuid4().hex, "password": uuid4().hex}
        assert client.post("/api/v1/auth/register", json=other).status_code == 201
        other_login = client.post("/api/v1/auth/login", data=other)
        assert other_login.status_code == 200
        other_headers = {"Authorization": "Bearer " + other_login.json()["access_token"]}
        assert client.get(download_path, headers=other_headers).status_code == 404
        assert client.get("/api/v1/files", headers=other_headers).json() == []

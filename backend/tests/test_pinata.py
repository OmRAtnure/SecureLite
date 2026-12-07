import httpx
import pytest

from backend.storage import Pinata, StorageError, UPLOAD_URL
from backend import crypto as c
from backend.config import ConfigurationError, gateway_url


def test_dashboard_gateway_hostname(monkeypatch):
    monkeypatch.setenv("PINATA_GATEWAY_URL", "demo-gateway.mypinata.cloud/")
    assert gateway_url() == "https://demo-gateway.mypinata.cloud"
    for invalid in ("http://demo-gateway.mypinata.cloud", "bad.example", "user@demo-gateway.mypinata.cloud"):
        monkeypatch.setenv("PINATA_GATEWAY_URL", invalid)
        with pytest.raises(ConfigurationError):
            gateway_url()


def test_mocked_pinata_v3_transport(monkeypatch):
    monkeypatch.setenv("PINATA_JWT", "test-jwt")
    monkeypatch.setenv("PINATA_GATEWAY_URL", "https://example.mypinata.cloud")
    monkeypatch.setenv("PINATA_GATEWAY_TOKEN", "test-gateway")
    cid = "b" + "a" * 58
    encrypted = c.seal(bytes(32), b"secret content", b"test")

    def respond(request):
        if request.method == "POST":
            assert str(request.url) == UPLOAD_URL
            assert request.headers["Authorization"] == "Bearer test-jwt"
            assert encrypted in request.content and b"secret content" not in request.content
            return httpx.Response(200, json={"data": {"cid": cid, "id": "pin"}})
        assert request.url.path == f"/ipfs/{cid}"
        assert request.headers["x-pinata-gateway-token"] == "test-gateway"
        assert "Authorization" not in request.headers
        return httpx.Response(200, content=encrypted)

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        store = Pinata(client)
        assert store.upload(encrypted, "file", 0) == (cid, "pin")
        assert store.read(cid, len(encrypted)) == encrypted
        for length in (1, len(encrypted) + 1):
            with pytest.raises(StorageError):
                store.read(cid, length)
        with pytest.raises(StorageError):
            store.read("../invalid", 10)


@pytest.mark.parametrize("status,body", [(401, {}), (503, {}), (200, {"data": {}})])
def test_mocked_upload_failure(monkeypatch, status, body):
    monkeypatch.setenv("PINATA_JWT", "test")
    monkeypatch.setenv("PINATA_GATEWAY_URL", "https://example.mypinata.cloud")
    with httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(status, json=body))) as client:
        with pytest.raises(StorageError):
            Pinata(client).upload(b"ciphertext", "id", 0)

from io import BytesIO
import os

import pytest

from backend import crypto


def test_kem_and_authenticated_key_recovery():
    public, private = crypto.kem.generate_keypair()
    capsule, shared = crypto.kem.encrypt(public)
    assert crypto.kem.decrypt(private, capsule) == shared
    dek, root = os.urandom(32), os.urandom(32)
    owner = crypto.context("private", "owner")
    protected = crypto.seal(root, private, owner)
    assert crypto.unseal(root, protected, owner) == private
    context = crypto.context("dek", "file", "owner")
    capsule, wrapped = crypto.wrap_key(public, dek, context)
    assert crypto.unwrap_key(private, capsule, wrapped, context) == dek
    with pytest.raises(crypto.IntegrityError):
        crypto.unwrap_key(private, capsule, wrapped, owner)
    with pytest.raises(crypto.IntegrityError):
        crypto.unseal(root, protected, b"other owner")


@pytest.mark.parametrize("size", [0, 1, crypto.BLOCK + 1])
def test_stream_cipher(size):
    data = os.urandom(size)
    dek, nonce = os.urandom(32), os.urandom(12)
    encrypted, recovered = BytesIO(), BytesIO()
    assert crypto.encrypt_stream(BytesIO(data), encrypted, dek, nonce, b"context", size) == (
        size, crypto.digest(encrypted.getvalue()))
    assert len(encrypted.getvalue()) == size + 16
    crypto.decrypt_stream(encrypted, recovered, dek, nonce, b"context")
    assert recovered.read() == data
    with pytest.raises(crypto.IntegrityError):
        crypto.decrypt_stream(encrypted, BytesIO(), dek, nonce, b"other context")


def test_stream_rejects_oversize():
    with pytest.raises(OverflowError):
        crypto.encrypt_stream(BytesIO(b"12"), BytesIO(), os.urandom(32), os.urandom(12), b"", 1)

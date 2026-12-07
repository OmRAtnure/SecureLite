import hashlib
import json
import os

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from pqcrypto.kem import ml_kem_768 as kem


BLOCK = 256 * 1024


class IntegrityError(ValueError):
    pass


def canonical(document):
    return json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


def context(*parts):
    return canonical(["SecureShare-Lite", 1, *map(str, parts)])


def digest(data):
    return hashlib.sha256(data).hexdigest()


def seal(key, data, aad):
    nonce = os.urandom(12)
    return nonce + AESGCM(key).encrypt(nonce, data, aad)


def unseal(key, box, aad):
    try:
        return AESGCM(key).decrypt(box[:12], box[12:], aad)
    except (ValueError, InvalidTag):
        raise IntegrityError("Authenticated key recovery failed") from None


def wrap_key(public, dek, aad):
    capsule, shared = kem.encrypt(public)
    key = derive(shared, capsule, aad)
    return capsule, seal(key, dek, aad)


def derive(shared, capsule, aad):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=hashlib.sha256(capsule).digest(),
                info=aad).derive(shared)


def unwrap_key(private, capsule, wrapped, aad):
    shared = kem.decrypt(private, capsule)
    return unseal(derive(shared, capsule, aad), wrapped, aad)


def encrypt_stream(source, target, key, nonce, aad, limit):
    cipher = Cipher(algorithms.AES(key), modes.GCM(nonce)).encryptor()
    cipher.authenticate_additional_data(aad)
    size = 0
    checksum = hashlib.sha256()
    while block := source.read(BLOCK):
        size += len(block)
        if size > limit:
            raise OverflowError("Upload exceeds size limit")
        data = cipher.update(block)
        checksum.update(data)
        target.write(data)
    cipher.finalize()
    target.write(cipher.tag)
    checksum.update(cipher.tag)
    target.seek(0)
    return size, checksum.hexdigest()


def decrypt_stream(source, target, key, nonce, aad):
    source.seek(-16, 2)
    remaining = source.tell()
    tag = source.read(16)
    source.seek(0)
    cipher = Cipher(algorithms.AES(key), modes.GCM(nonce, tag)).decryptor()
    cipher.authenticate_additional_data(aad)
    while remaining:
        block = source.read(min(BLOCK, remaining))
        if not block:
            raise IntegrityError("Truncated ciphertext")
        remaining -= len(block)
        target.write(cipher.update(block))
    try:
        cipher.finalize()
    except InvalidTag:
        raise IntegrityError("Ciphertext authentication failed") from None
    target.seek(0)

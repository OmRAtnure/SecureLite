import os
from uuid import uuid4

import httpx
import pytest

from backend import crypto as c
from backend.storage import Pinata


@pytest.mark.live
@pytest.mark.skipif(os.getenv("RUN_LIVE_PINATA") != "1", reason="set RUN_LIVE_PINATA=1 with Pinata credentials")
def test_live_pinata_ciphertext_roundtrip():
    fid = uuid4()
    ciphertext = c.seal(os.urandom(32), os.urandom(256), fid.bytes)
    with httpx.Client(timeout=45) as client:
        store = Pinata(client)
        cid, pin_id = store.upload(ciphertext, fid, 0)
        assert pin_id and c.digest(store.read(cid, len(ciphertext))) == c.digest(ciphertext)

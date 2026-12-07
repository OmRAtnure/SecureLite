import os
import re

import httpx

from .config import gateway_url, required

UPLOAD_URL = "https://uploads.pinata.cloud/v3/files"
CID = re.compile(r"b[a-z2-7]{20,120}")


class StorageError(RuntimeError):
    pass


class Pinata:
    def __init__(self, client):
        self.client = client
        self.jwt = required("PINATA_JWT")
        self.gateway = gateway_url()
        self.gateway_token = os.getenv("PINATA_GATEWAY_TOKEN")

    def upload(self, ciphertext, file_id, position):
        name = f"lite-{file_id}-{position}.bin"
        try:
            response = self.client.post(UPLOAD_URL, headers={"Authorization": f"Bearer {self.jwt}"},
                                        files={"file": (name, ciphertext, "application/octet-stream")},
                                        data={"network": "public", "cid_version": "v1", "name": name})
            response.raise_for_status()
            data = response.json()["data"]
            if not CID.fullmatch(data["cid"]) or not isinstance(data["id"], str) or not data["id"]:
                raise ValueError()
            return data["cid"], data["id"]
        except (httpx.HTTPError, KeyError, TypeError, ValueError):
            raise StorageError("Pinata upload failed") from None

    def read(self, cid, size):
        if not CID.fullmatch(cid):
            raise StorageError("Invalid CID")
        headers = {"x-pinata-gateway-token": self.gateway_token} if self.gateway_token else {}
        try:
            with self.client.stream("GET", f"{self.gateway}/ipfs/{cid}", headers=headers) as response:
                response.raise_for_status()
                content = bytearray()
                for block in response.iter_bytes(65536):
                    if len(content) + len(block) > size:
                        raise StorageError("Chunk exceeds expected size")
                    content.extend(block)
                if len(content) != size:
                    raise StorageError("Incomplete chunk")
                return bytes(content)
        except httpx.HTTPError:
            raise StorageError("Pinata retrieval failed") from None

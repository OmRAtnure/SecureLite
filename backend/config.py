import base64
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import dotenv_values
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parent
# A copied legacy configuration may point at the original database.
settings = dotenv_values(BACKEND / ".env", interpolate=False)
legacy = any(name.startswith("BLOCKCHAIN_") for name in settings)
for name, value in settings.items():
    if value is not None and (not legacy or name in {"PINATA_JWT", "PINATA_GATEWAY_URL", "PINATA_GATEWAY_TOKEN"}):
        os.environ.setdefault(name, value)


class ConfigurationError(RuntimeError):
    pass


def required(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigurationError(f"Configure {name}")
    return value


def database_url():
    try:
        url = make_url(required("DATABASE_URL"))
        if (url.get_backend_name() != "postgresql" or not url.host
                or not url.host.endswith(".neon.tech") or not url.database
                or not url.password or not url.username
                or set(url.query) - {"sslmode", "channel_binding"}
                or url.query.get("sslmode") not in ("require", "verify-full")):
            raise ValueError()
        return url.set(drivername="postgresql+psycopg")
    except Exception:
        raise ConfigurationError("Configure a Neon PostgreSQL TLS connection") from None


def custody_key():
    try:
        value = base64.b64decode(required("KEY_PROTECTION_KEY"), validate=True)
        if len(value) == 32:
            return value
    except ValueError:
        pass
    raise ConfigurationError("Configure a base64-encoded 256-bit custody key")


def jwt_key():
    key = required("JWT_SECRET_KEY")
    if len(key.encode()) < 32 or os.getenv("JWT_ALGORITHM", "HS256") != "HS256":
        raise ConfigurationError("Configure HS256 and a strong JWT secret")
    return key


def number(name, default, maximum):
    try:
        value = int(os.getenv(name, str(default)))
        if 1 <= value <= maximum:
            return value
    except ValueError:
        pass
    raise ConfigurationError(f"Invalid {name}")


def sizes():
    return (number("MAX_UPLOAD_SIZE_MB", 100, 1024) * 1048576,
            number("CHUNK_SIZE_MB", 5, 64) * 1048576)


def gateway_url():
    value = required("PINATA_GATEWAY_URL")
    if re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.mypinata\.cloud/?", value, re.I):
        value = "https://" + value
    url = urlsplit(value)
    if (url.scheme != "https" or not url.hostname or url.username or url.password
            or url.query or url.fragment or url.path.strip("/")):
        raise ConfigurationError("Configure an HTTPS Pinata gateway origin")
    return url.geturl().rstrip("/")

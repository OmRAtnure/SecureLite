from fastapi import FastAPI, HTTPException
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy.exc import SQLAlchemyError

from . import auth, files
from .config import ConfigurationError, custody_key, gateway_url, jwt_key, number, required, sizes
from .database import engine, require_lite_schema

app = FastAPI(title="SecureShare-Lite", version="1.0", redoc_url=None)
app.include_router(auth.router)
app.include_router(files.router)


class RequestBoundary:
    """Limit the incoming body before the multipart parser can fill temporary storage."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = 65536
        if scope["path"].rstrip("/") == "/api/v1/files/upload":
            try:
                limit += sizes()[0]
            except ConfigurationError:
                return await JSONResponse({"detail": "Check Lite configuration"}, 503)(scope, receive, send)
        received = 0

        async def bounded_receive():
            nonlocal received
            message = await receive()
            received += len(message.get("body", b""))
            if received > limit:
                raise HTTPException(413, "Request too large")
            return message

        length = dict(scope["headers"]).get(b"content-length")
        if length and int(length) > limit:
            return await JSONResponse({"detail": "Request too large"}, 413)(scope, receive, send)
        await self.app(scope, bounded_receive, send)


app.add_middleware(RequestBoundary)


@app.exception_handler(ConfigurationError)
@app.exception_handler(SQLAlchemyError)
async def unavailable(request, exc):
    return JSONResponse({"detail": "Check Lite configuration and database availability"}, 503)


@app.exception_handler(RequestValidationError)
async def invalid_request(request, exc):
    return JSONResponse({"detail": "Invalid request parameters"}, 422)


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready():
    try:
        custody_key()
        jwt_key()
        number("ACCESS_TOKEN_EXPIRE_MINUTES", 30, 1440)
        sizes()
        gateway_url()
        required("PINATA_JWT")
        with engine().connect() as connection:
            require_lite_schema(connection)
    except Exception:
        raise HTTPException(503, "Check Lite configuration and database schema") from None
    return {"status": "ready"}

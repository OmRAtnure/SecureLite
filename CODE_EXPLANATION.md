# Explaining SecureShare-Lite

Start the review with `backend/files.py`. The upload route turns a file into encrypted IPFS chunks. The download route turns those chunks back into a file for its owner. The remaining modules provide the database, authentication, cryptography and network operations called by those two routes.

## App and settings

### Follow a request

1. **Register and sign in.** `register` validates the username and password, hashes the password, and stores the public KEM key and protected private key. `login` verifies the password hash and returns a JWT. On later requests, `current_user` verifies the token and loads its user.
2. **Upload.** `upload` generates a random file key, calls `encrypt_stream` on the entire logical file, and calls `wrap_key` with the owner's public key. It reads the ciphertext in fixed-size chunks, hashes and pins each one, and saves its CID and position. It marks the file complete after the last chunk is recorded.
3. **Download.** `download` checks ownership and completion. `reconstruct` fetches chunks in order and verifies their sizes and hashes. `unseal` opens the owner's private key, `unwrap_key` recovers the file key, and `decrypt_stream` checks the GCM tag before the API sends any bytes.

### App and configuration functions

| Function | Caller and input | Output or effect |
| --- | --- | --- |
| `main.RequestBoundary.__call__` | Starlette supplies the HTTP request scope and receive/send functions. Its constructor holds the downstream app. | Checks Content-Length and counts bytes as they arrive. The upload limit allows 64 KiB for form overhead. Other requests allow 64 KiB. `bounded_receive` passes allowed input to the parser. An oversized body gets 413. |
| `main.invalid_request` | FastAPI passes a validation exception and request. | Returns a generic 422 without echoing user input. |
| `main.unavailable` | FastAPI passes a settings or SQLAlchemy exception. | Returns a generic 503 and keeps connection and query details out of the response. |
| `main.health` | Public `GET /health`, no input. | Returns an alive status when the process can handle requests. |
| `main.ready` | Public `GET /ready`, no input. | Validates application keys, expiry, sizes and Pinata settings. Reads the Lite revision from Neon. Returns 200 when ready or 503 when a check fails. |
| `config.required` | Settings helpers and Pinata pass an environment-variable name. | Returns its nonempty value or raises a configuration error. Process settings take precedence over the local env file. |
| `config.database_url` | The engine requests a connection URL. | Checks the PostgreSQL dialect, Neon hostname, credentials and TLS parameters. Returns a SQLAlchemy URL for psycopg. |
| `config.custody_key` | Registration, download and readiness need the master key. | Decodes the configured base64 value and returns exactly 32 bytes. |
| `config.jwt_key` | Login, token verification and readiness use this function. | Checks the signing secret and HS256 configuration and returns the signing key. |
| `config.number`, `config.sizes` | Login and readiness read bounded numbers. Upload and the request limiter call `sizes()`. | `number(name, default, maximum)` returns a positive integer. `sizes()` returns the file limit and chunk size in bytes. |

`config.gateway_url()` is called by readiness and the storage client. It takes the configured gateway, normalizes a bare Pinata hostname and validates the HTTPS origin.

## Database and public data shapes

| Function or model | Caller and input | Output or effect |
| --- | --- | --- |
| `database.engine` | Sessions, readiness, the verification CLI and Alembic need a connection pool. | Builds one cached SQLAlchemy engine with connection timeout, health checks and hidden SQL parameters. |
| `database.require_lite_schema` | The session dependency and readiness pass a connection or session. | Checks the Lite version marker and current schema. A mismatch prevents normal API work. |
| `database.verify_migration_target` | The read-only verification command and Alembic pass a connection and the selected `host/database`. | Compares the actual target and inspects existing public objects. Accepts an empty target or the recognized Lite schema. |
| `database.session` | FastAPI injects this dependency into protected and authentication routes. | Opens a session, checks the revision, yields the session and closes it after the request. FastAPI reuses it within a request. |
| `models.User`, `File`, `FileChunk` | SQLAlchemy maps instances added and queried by the routes. | Store a user's password hash and KEM keys, each file's owner and protected DEK, and each chunk's position and Pinata identifiers. The foreign keys and constraints are listed in the README. |
| `schemas.Registration.password_length` | Pydantic receives the registration password as `SecretStr`. | Validates its length and returns the secret value wrapper. `Registration` also enforces the username pattern. |
| `schemas.UserView`, `Token`, `FileView` | FastAPI serializes route results through these models. | Return public identity, a login token or file metadata. Database columns containing keys and password hashes stay private. |

`migrations/env.py` runs when Alembic starts. An online upgrade checks the target before passing its connection to Alembic. Offline SQL rendering uses the PostgreSQL dialect without connecting. `0001_lite.upgrade()` creates the three tables, constraints and owner index. Its `downgrade()` refuses to drop user data. `scripts/init_env.main()` reads the example template and creates a fresh env file with independent random secrets only when the path is unused.

## Authentication

| Function | Caller and input | Output or effect |
| --- | --- | --- |
| `auth.register` | Registration endpoint receives a validated username, password and session. | Checks for an existing name, hashes the password, generates a KEM key pair, protects the private key and commits the user. Returns public identity, or 409 for a duplicate. The unique constraint also covers concurrent registration. |
| `auth.login` | Login endpoint receives OAuth2 form fields and a session. | Verifies Argon2id and returns a signed, expiring bearer token. Unknown usernames also incur a password verification. Bad credentials get 401. |
| `auth.current_user` | FastAPI's `Actor` dependency supplies the bearer token and session for a protected route. | Verifies HS256, issuer and required claims, then reads the user by UUID. Returns the user or raises 401. |
| `auth.me` | `GET /api/v1/auth/me` receives the authenticated user. | Returns that user's ID and username. |

## Cryptography

The DEK encrypts one file. A separate wrapping key protects the DEK. The server master key protects the user's KEM private key. Each key has a different job.

| Function | Caller and input | Output or effect |
| --- | --- | --- |
| `crypto.context`, `canonical` | Registration and file routes pass a purpose, file/user identities and, for file contents, the filename. | `context` builds a versioned list. `canonical` turns it into deterministic JSON bytes. Both sides recreate these bytes as AES-GCM associated data. |
| `crypto.digest` | Chunk upload and reconstruction pass bytes. | Returns their SHA-256 as 64 hexadecimal characters. |
| `crypto.seal` | Registration passes the master key and KEM private key. Key wrapping passes a derived key and DEK. Both supply associated data. | Returns a fresh 12-byte nonce followed by AES-GCM ciphertext and tag. |
| `crypto.unseal` | Download and DEK recovery supply the same key, stored box and associated data. | Opens the box after authentication or raises `IntegrityError`. |
| `crypto.wrap_key` | Upload passes the owner's public key, DEK and identity context. | ML-KEM encapsulation yields the capsule and shared secret. Returns the capsule and sealed DEK. |
| `crypto.derive` | Wrapping and unwrapping pass the shared secret, capsule and identity context. | HKDF-SHA256 uses the capsule hash as salt and context as info. Returns a 32-byte wrapping key. |
| `crypto.unwrap_key` | Download passes the recovered private key, capsule, sealed DEK and identity context. | ML-KEM decapsulation recovers the shared secret. Derivation and authenticated unsealing recover the DEK. |
| `crypto.encrypt_stream` | Upload supplies readable input, writable temporary output, DEK, nonce, associated data and byte limit. | Encrypts in 256 KiB reads, appends the GCM tag and rewinds output. Returns original size and SHA-256 of ciphertext plus tag. |
| `crypto.decrypt_stream` | Download supplies reconstructed ciphertext, a private temporary output, DEK, nonce and associated data. | Reads the trailing tag, decrypts and finalizes GCM. On success, rewinds output. On authentication failure, raises an error and the caller discards the temporary plaintext. |

The 256 KiB cipher buffer only controls memory use. The separate 5 MiB default controls the size of an IPFS chunk. A 6 MiB file yields a 5 MiB first chunk and a second chunk of 1 MiB plus the 16-byte tag.

## File handling and storage

| Function | Caller and input | Output or effect |
| --- | --- | --- |
| `files.storage`, `Pinata.__init__` | FastAPI requests the storage dependency for upload or download. | Opens an HTTP client with timeouts and yields a Pinata client configured with backend credentials. Closes the HTTP client after use. |
| `files.safe_name` | Upload supplies the client filename. | Removes directory components, limits characters and length and supplies a fallback name. |
| `files.upload` | The upload endpoint gets an `UploadFile`, session, authenticated user and storage client. | Encrypts and wraps the DEK, creates an `UPLOADING` file row, hashes and pins each chunk and commits its metadata. Returns 201 after the `COMPLETED` commit. A storage failure records `FAILED` when the database is available. |
| `Pinata.upload` | The chunk loop passes ciphertext bytes, the file UUID and position. | Sends a public-network multipart upload to the Pinata v3 API. Checks the response and returns a CID and pin ID. The CID addresses bytes. The pin ID identifies the provider's record. |
| `files.list_files` | The list endpoint receives the session, authenticated user and optional pagination. | Filters by owner and returns public metadata newest first. The owner can see incomplete upload status. |
| `files.owned_file`, `detail` | Detail and download call `owned_file(db, file_id, user)`. | The query requires a matching ID and owner. Missing or inaccessible files get 404. `detail` returns public metadata for the matching row. |
| `files.reconstruct` | Download passes the session, file row, storage and temporary ciphertext target. | Queries chunks in position order. Checks contiguous positions, sizes, hashes, final size and whole-ciphertext digest. Writes verified chunks to the target. |
| `Pinata.read` | Reconstruction passes the CID and expected number of bytes. | Streams the gateway response, caps accumulation at the expected size and returns bytes. A restricted gateway receives its own token. |
| `files.download` | Download endpoint gets the UUID, session, actor and storage. | Requires a completed file, reconstructs it, recovers the owner key and DEK, and authenticates the decrypted file. Returns a binary attachment. Its `blocks` generator reads bounded pieces from verified plaintext and closes the file. |

## Explaining the tests

`backend/__init__.py` marks the application package. `requirements.txt` lists direct runtime and test dependencies. `pytest.ini` selects test paths and defines the live-test marker. `alembic.ini` locates the migrations, and `migrations/script.py.mako` is the template Alembic uses to generate a new revision.

- `test_crypto.py` directly exercises the ML-KEM library, key protection and streaming GCM, including modified associated data.
- `test_api.py` uses FastAPI's test client. Its local fixture replaces the session and Pinata dependencies, uses actual SQL constraints in memory, and keeps real hashing and encryption. Failure tests change exactly one chunk, row, nonce or key field before requesting a download.
- `test_pinata.py` replaces the HTTP transport to inspect upload and gateway requests, sizes, token scope and error responses. `test_isolation.py` checks database URL restrictions and the migration guard.
- `test_live_pinata.py` pins fresh ciphertext and fetches it. The optional Pinata test in `test_api.py` also runs a two-chunk upload and authenticated download with local metadata.
- `test_live_neon.py` registers an owner, uploads two files and reads the persisted CIDs through a separate Neon session. It compares SHA-256 after each gateway download and checks that signed-out users and a second account cannot download the owner's file.

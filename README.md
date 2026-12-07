# SecureShare-Lite

SecureShare-Lite is an owner-only encrypted file store for a college project review. A user registers, signs in, uploads a file, and downloads a verified copy. FastAPI exposes nine application endpoints and Swagger UI at `/docs`. The backend runs as one Python 3.12 process.

## Architecture

```mermaid
flowchart LR
    U[Swagger or Postman] -->|JWT and file| A[FastAPI]
    A -->|Users, protected keys and ordered chunk metadata| N[(Neon PostgreSQL)]
    A -->|Encrypted chunks| P[Pinata public IPFS pins]
    P -->|CID-addressed content| G[Pinata IPFS gateway]
    G -->|Encrypted chunks| A
    A -->|Verified original file| U
```

IPFS gives each chunk a content address. An accessible node holding the content can serve it by CID. Pinata is the sole pinning provider in this implementation. Authentication, metadata, key custody and decryption run on trusted centralized services.

## Source map

```text
Secure share lite/
  AGENTS.md                      Rules for working in this copy
  PROJECT_SPEC.md                Lite project requirements
  IMPLEMENTATION_PLAN.md         Implementation stages
  README.md                      Setup and review walkthrough
  CODE_EXPLANATION.md             Function-by-function review guide
  docs/IMPLEMENTATION_PROGRESS.md Measured tests and pending checks
  backend/
    __init__.py                  Python package
    main.py                      App, request limits, health and readiness
    config.py                    Settings, keys, provider URL validation
    database.py                  Neon sessions and read-only migration checks
    models.py                    Three SQLAlchemy models
    schemas.py                   Registration, token and public response fields
    auth.py                      Argon2id registration, login and JWT verification
    crypto.py                    ML-KEM-768, HKDF-SHA256, AES-256-GCM and SHA-256
    storage.py                   Pinata multipart upload and bounded gateway reads
    files.py                     Upload, owner listing, metadata and download
    migrations/                  Alembic environment, template and 0001_lite revision
    scripts/init_env.py          Generate fresh project secrets on a new installation
    tests/                       API, cryptography, isolation and provider tests
    .env.example                 Blank template
    alembic.ini, pytest.ini      Migration and test entry points
    requirements.txt             Python dependencies
```

The local `.tools/` and `.venv/` directories contain the Python toolchain. An ignored `.legacy-copy/` in this converted workspace preserves superseded files outside the application and migration paths. The Git checkout contains the active source.

## Database schema

| Table | Columns and relationships |
| --- | --- |
| `users` | UUID `id` (primary key), unique lowercase `username`, `password_hash`, `kem_public_key`, `encrypted_kem_private_key`, `created_at` |
| `files` | UUID `id` (primary key), indexed `owner_id` → `users.id`, `filename`, `original_size`, `encryption_nonce`, `kem_capsule`, `wrapped_dek`, `ciphertext_sha256`, `status`, `created_at` |
| `file_chunks` | UUID `id` (primary key), `file_id` → `files.id`, zero-based `position`, `cid`, `pin_id`, `size`, `sha256`. The pair `(file_id, position)` is unique. |

One user owns many files. One file has one or more chunk rows. Even an empty file produces a 16-byte GCM tag. Alembic stores the revision in its own bookkeeping table.

## How a file travels through the system

1. **Register.** The API validates a 3–64 character username and a 12–128 character password. It normalizes the username, hashes the password with Argon2id, generates an ML-KEM-768 key pair and encrypts the private key with the server's 32-byte master key. The public response contains only the user ID and username.
2. **Sign in.** Login accepts OAuth2 form fields, verifies the stored hash and issues a short-lived HS256 JWT. Protected routes verify its signature, issuer, expiry and user ID.
3. **Encrypt.** Upload assigns a UUID, sanitizes the filename and generates a random 32-byte data encryption key (DEK) and 12-byte nonce. The backend encrypts the entire logical file with one AES-GCM operation, in bounded reads, writing ciphertext and the final 16-byte tag to temporary storage.
4. **Protect the DEK.** ML-KEM encapsulation with the owner's public key yields a capsule and shared secret. HKDF-SHA256 derives a wrapping key. AES-GCM protects the DEK with that key. The private key box and wrapped DEK each carry their own nonce and tag. Associated data binds keys and file content to their intended identities.
5. **Chunk and pin.** The backend reads fixed-size pieces from the encrypted temporary file, hashes each piece, and uploads it separately to Pinata. It records the position, size, hash, CID and pin ID after each success. It commits `COMPLETED` after the last chunk row. Failed or interrupted uploads are ineligible for download.
6. **Retrieve.** A database query selects the file by both file ID and authenticated owner ID. The backend reads metadata in position order, retrieves each CID, checks each length and SHA-256, and verifies the reconstructed ciphertext size and SHA-256.
7. **Decrypt and return.** The master key opens the owner's private key. ML-KEM decapsulation and HKDF reproduce the wrapping key, which opens the DEK. AES-GCM decrypts to a temporary file. Only a successful final tag check allows the API to start the binary response.

## Start the prepared workspace

The ignored `backend/.env` in this copy contains the verified Lite Neon connection, Pinata settings and fresh Lite application keys. The initial migration has been applied. From the repository root, run:

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open `http://127.0.0.1:8000/docs` and follow the review procedure below. Stop the server with Ctrl+C.

## Set up another installation on Windows

Run PowerShell commands from the repository root. In this prepared copy, `.venv\Scripts\python.exe` already contains the tested dependencies. For a fresh checkout with Python 3.12 installed:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/scripts/init_env.py
```

On a new installation the initializer writes fresh, independent encryption and JWT secrets to ignored `backend/.env`. It preserves an existing file. Back up the master key securely before storing files. Future runs need the same key to open registered users' private keys.

| Setting | Value |
| --- | --- |
| `DATABASE_URL` | The dedicated Lite Neon PostgreSQL connection string with `sslmode=require` or `verify-full` |
| `PINATA_JWT` | Backend Pinata credential with public upload permission |
| `PINATA_GATEWAY_URL` | HTTPS origin of the Pinata gateway, or its bare `*.mypinata.cloud` hostname |
| `PINATA_GATEWAY_TOKEN` | Gateway access token if required, otherwise empty |
| `KEY_PROTECTION_KEY` | Base64 encoding of 32 random bytes, generated by the initializer |
| `JWT_SECRET_KEY` | Independent random signing secret, generated by the initializer |
| `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` | `HS256`, `30` |
| `CHUNK_SIZE_MB`, `MAX_UPLOAD_SIZE_MB` | `5`, `100`. Each MB here is 1,048,576 bytes. |

Enter provider credentials privately in the new ignored `backend/.env`, or set them as process environment variables. A legacy configuration containing chain settings supplies only its Pinata values. In this prepared workspace, the pre-conversion file is preserved in an ignored private backup.

**Verify and migrate.** Select a separate Lite database or isolated branch in the Neon console. For a branch that inherited the original tables, create an empty database on that branch. Copy its endpoint hostname (including the pooler suffix if used) and database name independently from that selection. A hostname and database name contain no password. Use the same connection mode in `DATABASE_URL`.

```powershell
$target = Read-Host 'Dedicated Lite endpoint-host/database'
.\.venv\Scripts\python.exe -m backend.database $target
if ($LASTEXITCODE -ne 0) { throw 'Lite target verification failed' }
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini -x "target=$target" upgrade head
if ($LASTEXITCODE -ne 0) { throw 'Lite migration failed' }
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

The verifier opens a read-only transaction. The migration repeats the target and schema checks on its own connection. Normal startup never applies migrations. On subsequent starts, use the Uvicorn command with the same settings. Open `http://127.0.0.1:8000/docs`. Liveness is available without providers. Readiness requires valid application settings and a reachable Lite schema. It checks Pinata configuration locally. Upload and download exercise the Pinata network.

## Review demonstration in Swagger

1. Start the API. Run `GET /health` and `GET /ready` in Swagger. Both should return 200 before a live demonstration.
2. Select **Try it out** on `POST /api/v1/auth/register`. Supply a new username and a dummy password of at least 12 characters. Expect 201. Submit the same username again to see 409.
3. Use `POST /api/v1/auth/login` with the same username and password in the form to see a token response. Click **Authorize**, enter the same credentials, and leave client ID and secret empty. Swagger obtains its own bearer token. Check `GET /api/v1/auth/me`.
4. Prepare non-sensitive files. These PowerShell commands create a small text file and a file of exactly 6 MiB in a new temporary directory.

   ```powershell
   $demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("lite-demo-" + [guid]::NewGuid()))
   Set-Content -LiteralPath (Join-Path $demo.FullName 'small.txt') -Value 'SecureShare-Lite review'
   [IO.File]::WriteAllBytes((Join-Path $demo.FullName 'large.bin'), [byte[]]::new(6MB))
   $demo.FullName
   ```

5. Call `POST /api/v1/files/upload` twice, choosing each file in turn. Expect 201 and `COMPLETED`. At the default chunk size the 6 MiB input yields two pins. Use `GET /api/v1/files` to list them, then `GET /api/v1/files/{file_id}` to inspect one.
6. Execute `GET /api/v1/files/{file_id}/download` for the larger file and save the response as `downloaded.bin` in that temporary directory. Compare the hashes in the same PowerShell session. The result should be `True`.

   ```powershell
   (Get-FileHash (Join-Path $demo.FullName 'large.bin')).Hash -eq (Get-FileHash (Join-Path $demo.FullName 'downloaded.bin')).Hash
   ```

7. Register a second user, switch Swagger authorization to that user, and request the first user's file ID. Metadata and download return 404. The second user's list excludes the first user's files.

## Review demonstration in Postman

1. Create a local collection with `baseUrl` set to `http://127.0.0.1:8000`. Send `GET {{baseUrl}}/ready`.
2. Send `POST {{baseUrl}}/api/v1/auth/register` with a raw JSON body containing `username` and `password`. Supply a fresh dummy account.
3. Send `POST {{baseUrl}}/api/v1/auth/login` using **Body → x-www-form-urlencoded** with those same fields. Keep the returned `access_token` private in Postman. Choose **Bearer Token** for the remaining requests and paste the value into the token field.
4. Send `GET {{baseUrl}}/api/v1/auth/me`. Send `POST {{baseUrl}}/api/v1/files/upload` with **Body → form-data**, field name `file`, type **File**, and select the 6 MiB file. Postman supplies the multipart boundary. Copy the returned `id` into a local variable `fileId`.
5. Send `GET {{baseUrl}}/api/v1/files`, then `GET {{baseUrl}}/api/v1/files/{{fileId}}`. Download with `GET {{baseUrl}}/api/v1/files/{{fileId}}/download` and **Save response to file**. Use the hash comparison above. Repeat the ownership check with a second user's token.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Local API tests use an in-memory SQLite fixture and in-memory chunk storage. The production session accepts only TLS Neon PostgreSQL connections. The provider transport tests inspect multipart requests and gateway responses locally. The cryptography is real in every workflow test.

For live checks, select the relevant command in a configured session. These checks create fresh non-sensitive encrypted pins. The Neon test also creates a new test account and files in the migrated Lite database.

```powershell
$env:RUN_LIVE_PINATA = '1'
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_live_pinata.py backend/tests/test_api.py::test_real_pinata_with_local_metadata
Remove-Item Env:RUN_LIVE_PINATA

$env:RUN_LIVE_NEON = '1'
.\.venv\Scripts\python.exe -m pytest -q backend/tests/test_live_neon.py
Remove-Item Env:RUN_LIVE_NEON
```

The measured outcomes, including the status of the live database check, are in [implementation progress](docs/IMPLEMENTATION_PROGRESS.md).

## Limitations and future scope

- The server can decrypt user files. Losing its master key can make files unrecoverable. A compromised backend can access plaintext. Temporary disk capacity must accommodate the incoming upload, encrypted stream and verified output.
- Neon holds ownership and integrity metadata. Availability depends on the database, Pinata and an accessible IPFS node holding each chunk. Independent replication and recovery from lost pins are future work.
- A failed request can leave pins behind. Known pin IDs survive in chunk rows, but a crash between a successful pin and its database commit can leave an unrecorded pin. A stopped upload can remain `UPLOADING`. A retry creates a new file ID. The API never serves incomplete files and has no unpin operation.
- Key rotation, an operator recovery procedure for interrupted uploads, and independent pinning providers are possible extensions.

The [code explanation](CODE_EXPLANATION.md) follows the functions in request order.
#   S e c u r e L i t e  
 
# SecureShare-Lite

SecureShare-Lite lets each user upload and download their own encrypted files. The backend verifies every chunk and the file's authentication tag before returning any plaintext.

## Architecture and stack

```text
Swagger UI or Postman
         |
         v
Python 3.12 / FastAPI
         |-- SQLAlchemy + psycopg --> Neon PostgreSQL (users, protected keys, chunk order)
         |-- encrypted chunks -----> Pinata (public IPFS pins)
         |<-- chunks by CID -------- Pinata IPFS gateway
```

The backend hashes passwords with Argon2id and authenticates requests with a JWT. Each upload gets a new AES-256-GCM data key. ML-KEM-768 and HKDF-SHA256 protect that key for the owner. SHA-256 verifies individual chunks and the reconstructed ciphertext.

| Database table | What it stores |
| --- | --- |
| `users` | Username, password hash, public KEM key and encrypted private KEM key |
| `files` | Owner, filename, size, nonce, KEM capsule, wrapped data key, ciphertext hash and upload status |
| `file_chunks` | File ID, position, IPFS content identifier (CID), Pinata pin ID, size and chunk hash |

## Project layout

```text
README.md
CODE_EXPLANATION.md
.gitignore
backend/
  __init__.py       main.py           config.py
  database.py       models.py         schemas.py
  auth.py           crypto.py         storage.py          files.py
  requirements.txt  alembic.ini       pytest.ini          .env.example
  migrations/
    env.py          script.py.mako    versions/0001_lite.py
  scripts/init_env.py
  tests/
    test_api.py         test_crypto.py       test_isolation.py
    test_pinata.py      test_live_pinata.py  test_live_neon.py
```

The local installation also contains the ignored `.venv/` and `backend/.env`. The [code guide](CODE_EXPLANATION.md) explains each module and traces the upload and download functions.

## Start the configured application

Run this command in PowerShell from the repository root.

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [Swagger UI](http://127.0.0.1:8000/docs). `GET /health` checks the process. `GET /ready` validates local settings and connects to the migrated Neon database. An upload and download exercise Pinata.

## Set up a fresh installation

Install Python 3.12, create an environment and install the direct dependencies. The following commands use the Windows Python launcher.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe backend/scripts/init_env.py
```

The initializer uses `backend/.env.example` to create `backend/.env` and generates independent encryption and signing keys. It preserves an existing file. Fill in the provider settings privately. Process environment variables take precedence.

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | Dedicated Neon PostgreSQL URL with TLS (`sslmode=require` or `verify-full`) |
| `PINATA_JWT` | Backend credential for uploading public encrypted pins |
| `PINATA_GATEWAY_URL` | HTTPS gateway origin or bare Pinata gateway hostname |
| `PINATA_GATEWAY_TOKEN` | Gateway credential when required, otherwise empty |
| `KEY_PROTECTION_KEY` | Base64-encoded 32-byte key that protects users' private keys. Preserve it to retain access to existing files. |
| `JWT_SECRET_KEY` | Secret used to sign and verify login tokens |
| `JWT_ALGORITHM` | Supported signing algorithm, `HS256` |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Token lifetime, default 30 minutes |
| `CHUNK_SIZE_MB` | Encrypted chunk size, default 5 MiB |
| `MAX_UPLOAD_SIZE_MB` | Maximum plaintext upload size, default 100 MiB |

For a fresh database, select its endpoint hostname and database name in Neon. Verify that target, then apply the migration once. The configured workspace already has this schema.

```powershell
$target = Read-Host 'Dedicated Neon hostname/database'
.\.venv\Scripts\python.exe -m backend.database $target
if ($LASTEXITCODE -ne 0) { throw 'Database verification failed' }
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini -x "target=$target" upgrade head
```

## API endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/health` | Check that the server responds |
| GET | `/ready` | Check configuration and database readiness |
| POST | `/api/v1/auth/register` | Register with a JSON username and password |
| POST | `/api/v1/auth/login` | Exchange form credentials for a bearer token |
| GET | `/api/v1/auth/me` | Read the signed-in user's identity |
| POST | `/api/v1/files/upload` | Upload a multipart field named `file` |
| GET | `/api/v1/files` | List the current user's files |
| GET | `/api/v1/files/{file_id}` | Inspect an owned file and its status |
| GET | `/api/v1/files/{file_id}/download` | Download a completed, verified file |

## Try it in Swagger

1. Start the server, open `/docs` and run `GET /ready`. Expect 200.
2. Open the register route, choose **Try it out**, and enter a new username (3–64 characters) and a dummy password (12–128 characters). Expect 201.
3. Click **Authorize** and enter the same credentials. Run the identity route to check which user is signed in.
4. Create a 6 MiB dummy file with the PowerShell snippet below. Upload it using the file picker. At the default size the encrypted file produces two chunks. Expect status `COMPLETED`.
5. List your files, copy the uploaded file ID, and call its metadata and download routes. Save the download as `downloaded.bin` in the same temporary directory. The hash comparison below should return `True`.
6. Register a second user, switch authorization and request the same file. The second user gets 404. A request without a bearer token gets 401.

```powershell
$demo = New-Item -ItemType Directory -Path (Join-Path $env:TEMP ("lite-" + [guid]::NewGuid()))
$sourceFile = Join-Path $demo.FullName 'sample.bin'
[IO.File]::WriteAllBytes($sourceFile, [byte[]]::new(6MB))
$sourceFile
# After saving the download beside sample.bin
(Get-FileHash $sourceFile -Algorithm SHA256).Hash -eq (Get-FileHash (Join-Path $demo.FullName 'downloaded.bin') -Algorithm SHA256).Hash
```

## Try it in Postman

1. Set a local `baseUrl` variable to `http://127.0.0.1:8000`. Send the register request with **Body → raw → JSON** containing `username` and `password`.
2. Send the login request with **Body → x-www-form-urlencoded** and the same fields. Set **Authorization → Bearer Token** on protected requests using the returned `access_token`.
3. Send the upload request with **Body → form-data**. Set field `file` to type **File** and select the dummy file. Copy the returned ID.
4. List your files. Insert the ID in the metadata and download URLs. Save the download to disk and compare hashes using the Swagger example. Switch to another user's token to check owner-only access.

## Automated tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend/tests -q
```

Local tests exercise real cryptography and use in-memory database and storage fixtures. To run the full live Neon and Pinata test, use a configured test account for the providers. This creates dummy users, records and encrypted pins.

```powershell
$env:RUN_LIVE_NEON = '1'
.\.venv\Scripts\python.exe -m pytest backend/tests/test_live_neon.py -q
Remove-Item Env:RUN_LIVE_NEON
```

The separate `RUN_LIVE_PINATA=1` test switch enables the Pinata-only checks. Both switches are optional and apply only to pytest.

## Limitations

- The backend controls decryption and needs temporary disk space. Losing the master key can make stored files unrecoverable.
- Pinata is the sole pinning provider. Download availability depends on reachable IPFS content and Neon metadata.
- An interrupted upload can leave partial pins and an incomplete file record. Only completed files can be downloaded. Retrying creates a new file ID.

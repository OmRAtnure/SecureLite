# SecureShare-Lite — Simplified Project Implementation

## 1. Objective

This workspace contains a copy of my existing final-year project, SecureShare.

I want to convert this copy into a simplified, independently runnable version that demonstrates our current project implementation during a college project progress review.

Our primary objectives are:

- Functional implementation.
- Simple, readable and maintainable code.
- Minimum unnecessary complexity.
- Easy understanding and explanation of every source file during a project review.
- Reuse existing working functionality wherever possible.

Do not overengineer the application. Assume that students need to understand and explain the complete codebase.

Do not modify the original project or its database.

## 2. Final technology stack

| Component | Technology |
|---|---|
| Programming language | Python |
| Backend | FastAPI |
| Database | Neon PostgreSQL |
| ORM | SQLAlchemy |
| Authentication | JWT |
| Password hashing | Argon2id |
| File encryption | AES-256-GCM |
| Post-quantum key establishment | ML-KEM-768 |
| Key derivation | HKDF-SHA256 |
| Integrity verification | SHA-256 |
| Chunking | Fixed-size chunking |
| Decentralized storage protocol | IPFS |
| IPFS pinning provider | Pinata |
| API testing | Swagger and Postman |

## 3. Features to retain

Inspect the existing codebase and retain or simplify the following working features:

- User registration.
- User login.
- JWT authentication.
- Argon2id password hashing.
- ML-KEM-768 key pair generation.
- AES-256-GCM file encryption and decryption.
- ML-KEM and HKDF-based protection of file encryption keys.
- Existing fixed-size chunking logic.
- SHA-256 chunk integrity verification.
- Pinata IPFS uploading and pinning.
- IPFS gateway retrieval.
- File reconstruction.
- File downloading.
- Listing uploaded files.
- File ownership verification.
- PostgreSQL metadata storage.

## 4. Components to completely remove

Remove the following components from the simplified project:

- Blockchain integration.
- Ethereum.
- Solidity smart contracts.
- Hardhat.
- Web3.py.
- Blockchain transactions and commitments.
- Blockchain verification.
- ML-DSA digital signatures.
- Signed manifests.
- File sharing and recipient permissions.
- Access grant and revocation functionality.
- Audit logging.
- Unnecessary modules, dependencies, configuration, scripts and documentation.

Retain all metadata required for encryption, key recovery, chunk ordering and integrity verification.

Do not implement independent multi-node replication or erasure coding at this stage.

## 5. User registration workflow

1. Accept a username and password.
2. Validate the registration details.
3. Check whether the username already exists.
4. Hash the password using Argon2id.
5. Generate an ML-KEM-768 public and private key pair using the existing pqcrypto library.
6. Protect the private key using the server-side master key and AES-GCM.
7. Store the user information, password hash, public key and encrypted private key in PostgreSQL.
8. Return a successful registration response.

Never store plaintext passwords or unprotected private keys.

## 6. User login workflow

1. Accept username and password.
2. Retrieve the user from PostgreSQL.
3. Verify the password using Argon2id.
4. Generate a JWT access token.
5. Use the token to authenticate protected endpoints.

Keep authentication straightforward and secure.

## 7. File upload workflow

Preserve the existing encryption-first, fixed-size chunking approach.

1. Authenticate the user using JWT.
2. Accept and validate the uploaded file.
3. Generate a unique file ID.
4. Generate a random 256-bit AES data encryption key (DEK).
5. Generate a unique 96-bit nonce.
6. Encrypt the complete file using AES-256-GCM.
7. Use the owner's ML-KEM public key to generate an encapsulation and shared secret.
8. Use HKDF-SHA256 to derive a key-encryption key from the shared secret.
9. Protect the file's AES encryption key using AES-GCM.
10. Split the encrypted file into fixed-size chunks.
11. Calculate the SHA-256 hash of each chunk.
12. Upload each encrypted chunk separately to Pinata IPFS.
13. Receive the CID and Pinata pin ID for each chunk.
14. Store the chunk metadata, file metadata, nonce, ML-KEM capsule and protected AES key in PostgreSQL.
15. Mark the file as completed only after every chunk has been successfully uploaded and recorded.

Retain the existing configurable chunk size.

Default configuration:

- CHUNK_SIZE_MB=5
- MAX_UPLOAD_SIZE_MB=100

Do not replace fixed-size chunking with a fixed number of chunks.

Keep the existing streaming or temporary-file approach if it avoids unnecessary memory consumption without adding excessive complexity.

## 8. File retrieval and download workflow

1. Authenticate the requesting user.
2. Verify that the user owns the requested file.
3. Retrieve file metadata and ordered chunk records from PostgreSQL.
4. Fetch each encrypted chunk from IPFS using its CID.
5. Verify the size and SHA-256 hash of every chunk.
6. Reconstruct the encrypted file in the original chunk order.
7. Recover the user's protected ML-KEM private key.
8. Perform ML-KEM decapsulation.
9. Use HKDF-SHA256 to derive the key-encryption key.
10. Recover the original AES data encryption key.
11. Decrypt the reconstructed file using AES-256-GCM.
12. Verify the GCM authentication tag.
13. Return the original file only after successful authenticated decryption.

Reject unauthorized access, missing chunks, corrupted chunks and failed decryption.

## 9. Simplified database structure

Prefer only three main database tables.

### users

- id
- username
- password_hash
- kem_public_key
- encrypted_kem_private_key
- created_at

### files

- id
- owner_id
- filename
- original_size
- encryption_nonce
- kem_capsule
- wrapped_dek
- ciphertext_sha256
- status
- created_at

### file_chunks

- id
- file_id
- position
- cid
- pin_id
- size
- sha256

Add necessary fields, constraints and cryptographic metadata if required for correctness.

Preserve primary keys, foreign keys, unique usernames and unique chunk positions per file.

Since file sharing is being removed, separate recipient key-envelope tables should not be necessary.

Create a clean migration for this simplified schema.

IMPORTANT: Use a separate Neon database or isolated database branch. Never execute destructive migrations against the original project's database.

## 10. Preferred project structure

Keep the project structure as simple as reasonably possible.

```text
SecureShare-Lite/
├── backend/
│   ├── main.py
│   ├── config.py
│   ├── database.py
│   ├── models.py
│   ├── schemas.py
│   ├── auth.py
│   ├── crypto.py
│   ├── storage.py
│   ├── files.py
│   ├── migrations/
│   ├── tests/
│   ├── requirements.txt
│   └── .env.example
├── .gitignore
└── README.md
```

Responsibilities:

- main.py: FastAPI application initialization.
- config.py: Environment variables and application settings.
- database.py: PostgreSQL connection and database sessions.
- models.py: SQLAlchemy database models.
- schemas.py: Request and response schemas.
- auth.py: Registration, login, JWT and password hashing.
- crypto.py: AES-GCM, ML-KEM, HKDF and SHA-256.
- storage.py: Pinata upload and IPFS retrieval.
- files.py: File upload, chunking, reconstruction and download workflows.

This structure is a guideline. Make reasonable adjustments when necessary, but avoid unnecessary directory nesting and excessive abstraction.

## 11. Code simplicity requirements

This is one of the most important requirements.

- Prefer straightforward Python functions.
- Use meaningful variable and function names.
- Use simple control flow.
- Avoid unnecessary classes.
- Avoid repository patterns and excessive service layers.
- Avoid unnecessary design patterns.
- Avoid duplicating functionality.
- Use clear and beginner-friendly comments for important operations.
- Keep cryptographic operations in a dedicated module.
- Use existing cryptographic libraries instead of implementing algorithms manually.
- Remove unused code and imports.
- Do not introduce microservices, Docker, Redis, Celery or Kubernetes.
- Preserve essential security, authenticated encryption, ownership checks and error handling.

The objective is not simply to reduce the number of lines. The objective is to make every remaining line understandable and purposeful.

## 12. API endpoints

Implement or retain the following endpoints:

```text
GET  /health
GET  /ready

POST /api/v1/auth/register
POST /api/v1/auth/login
GET  /api/v1/auth/me

POST /api/v1/files/upload
GET  /api/v1/files
GET  /api/v1/files/{file_id}
GET  /api/v1/files/{file_id}/download
```

Ensure that all endpoints can be tested using Swagger and Postman.

Do not add unrelated endpoints.

## 13. Environment configuration

Retain only the necessary environment variables.

```env
DATABASE_URL=

PINATA_JWT=
PINATA_GATEWAY_URL=
PINATA_GATEWAY_TOKEN=

KEY_PROTECTION_KEY=

JWT_SECRET_KEY=
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30

CHUNK_SIZE_MB=5
MAX_UPLOAD_SIZE_MB=100
```

Requirements:

- Keep the Pinata JWT strictly on the backend.
- Support an empty Pinata gateway token when the configured gateway allows it.
- Use a separate database connection for SecureShare-Lite.
- Generate separate application secrets for the simplified project.
- Never hardcode or expose credentials.
- Never commit the .env file.
- Do not print secrets in logs or reports.
- Remove all blockchain environment variables.

## 14. Decentralized storage architecture

The application follows a hybrid architecture.

Centralized components:

- FastAPI backend.
- User authentication.
- Neon PostgreSQL metadata database.
- Server-managed cryptographic keys.
- Pinata as the hosted pinning provider.

Decentralized storage protocol:

- IPFS peer-to-peer network.
- Content-based addressing using CIDs.
- Independently addressed encrypted file chunks.
- Location-independent retrieval from accessible IPFS nodes holding the content.

Do not claim that the application implements independently verified multi-node replication, guaranteed fault tolerance or complete decentralization.

Pinata is currently our only pinning provider. Independent replication is reserved for future development.

## 15. Testing requirements

Perform actual tests covering:

1. Successful user registration.
2. Duplicate registration rejection.
3. Successful user login.
4. Invalid password rejection.
5. JWT authentication.
6. ML-KEM encapsulation and decapsulation.
7. AES encryption key protection and recovery.
8. AES-GCM encryption and decryption.
9. Small file upload.
10. Large file upload that produces multiple chunks.
11. Successful Pinata uploads.
12. CID and metadata persistence in Neon PostgreSQL.
13. File chunk ordering and reconstruction.
14. Successful original file retrieval.
15. SHA-256 comparison between the original and downloaded files.
16. Unauthorized file access rejection.
17. Corrupted chunk rejection.
18. Failed authenticated decryption rejection.
19. Safe handling of incomplete uploads.
20. Application startup without any blockchain or Hardhat processes.

Use real Neon and Pinata integrations when valid credentials are available. Use non-sensitive dummy files.

Clearly distinguish mocked tests from successful live integration tests.

## 16. Documentation requirements

Create a simple README containing:

- Project overview.
- Architecture diagram.
- Technology stack.
- Folder structure.
- Responsibilities of each source file.
- Database schema.
- Registration workflow.
- Login workflow.
- Encryption and key protection workflow.
- Chunking workflow.
- Pinata uploading workflow.
- File retrieval and decryption workflow.
- Environment setup instructions.
- Application startup commands.
- Step-by-step Swagger testing instructions.
- Step-by-step Postman testing instructions.
- Current limitations.
- Future development scope.

Additionally, create a CODE_EXPLANATION.md file that explains every important function, where it is called, what inputs it receives and what output it returns.

Explain the code in simple language suitable for a student preparing for a project review.

## 17. Implementation approach

Follow these stages:

Stage 1: Inspect the existing project and identify reusable code.

Stage 2: Confirm workspace isolation and safe database configuration.

Stage 3: Remove blockchain and unrelated functionality.

Stage 4: Simplify the project structure and database schema.

Stage 5: Retain and simplify authentication and cryptography.

Stage 6: Retain the existing encryption, chunking, Pinata upload and retrieval logic.

Stage 7: Run functional, security and live integration tests.

Stage 8: Prepare documentation and explain the completed codebase.

Proceed with implementation rather than only suggesting changes. Do not make destructive changes to the original project or its database.

At completion, provide:

- Implementation summary.
- Final folder structure.
- Features retained and removed.
- Database schema.
- Test results.
- Remaining limitations.
- Exact application startup instructions.
- Complete end-to-end demonstration procedure.

The final result must be a small, functional, secure and easily explainable version of our existing SecureShare project.
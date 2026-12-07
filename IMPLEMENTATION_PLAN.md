# Implementation plan

1. Inspect the copied code and check workspace and credential isolation.
2. Retain streaming AES-GCM, ML-KEM key wrapping, Argon2id, Pinata and ordered chunk processing.
3. Replace the old API and schema with the owner-only Lite workflows.
4. Test the API, failure paths and cryptography locally. Test live providers independently when credentials and a dedicated database are available.
5. Document setup, review procedures and measured results. Resume from docs/IMPLEMENTATION_PROGRESS.md.

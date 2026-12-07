"""Initialize a fresh ignored backend/.env once. Values are never displayed."""
import base64
import secrets
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    template = (root / ".env.example").read_text(encoding="utf8")
    template = template.replace("KEY_PROTECTION_KEY=\n",
                                "KEY_PROTECTION_KEY=" + base64.b64encode(secrets.token_bytes(32)).decode() + "\n")
    template = template.replace("JWT_SECRET_KEY=\n", "JWT_SECRET_KEY=" + secrets.token_urlsafe(48) + "\n")
    try:
        with (root / ".env").open("x", encoding="utf8") as target:
            target.write(template)
    except FileExistsError:
        print("Existing backend/.env preserved. See README for setup in a copied workspace.")
    else:
        print("Created backend/.env with fresh Lite keys. Configure Neon and Pinata.")


if __name__ == "__main__":
    main()

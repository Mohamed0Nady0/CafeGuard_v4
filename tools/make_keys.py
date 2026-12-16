from pathlib import Path
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

pub = Path(__file__).parent.parent / "pubkey.py"
if 'PUBLIC_KEY = ""' not in pub.read_text():
    raise SystemExit("Key already exists")
key = Ed25519PrivateKey.generate()
pub.write_text(f'PUBLIC_KEY = "{key.public_key().public_bytes_raw().hex()}"\n')
print("Add this as GitHub secret SIGNING_KEY (never commit it):\n" + key.private_bytes_raw().hex())

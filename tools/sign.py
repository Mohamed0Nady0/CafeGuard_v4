import os, sys
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

sys.path.insert(0, ".")
from version import VERSION
from pubkey import PUBLIC_KEY

tag = os.environ["GITHUB_REF_NAME"]
key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(os.environ["SIGNING_KEY"].strip()))
assert tag == "v" + VERSION, "tag does not match version.py"
assert key.public_key().public_bytes_raw().hex() == PUBLIC_KEY, "key does not match pubkey.py"
with open("dist/CafeGuard.exe", "rb") as f:
    data = f.read()
with open("dist/CafeGuard.exe.sig", "wb") as f:
    f.write(key.sign(tag.encode() + b"\n" + data))

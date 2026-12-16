"""Self update from GitHub Releases. Only installs files signed with your private key."""
import json, os, subprocess, sys, urllib.request
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from pubkey import PUBLIC_KEY
from version import VERSION

API = "https://api.github.com/repos/Mohamed0Nady0/CafeGuard_v4/releases/latest"


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "CafeGuard"}), timeout=15) as r:
        return r.read()


def number(v):
    return tuple(int(x) for x in v.lstrip("v").split("."))


def update_and_restart():
    if not getattr(sys, "frozen", False) or not PUBLIC_KEY:
        return False
    exe = sys.executable
    old, new = exe + ".old", exe + ".new"
    try:
        if os.path.exists(old):
            os.remove(old)
    except OSError:
        pass
    try:
        rel = json.loads(get(API))
        tag = rel["tag_name"]
        if number(tag) <= number(VERSION):
            return False
        files = {a["name"]: a["browser_download_url"] for a in rel["assets"]}
        data = get(files["CafeGuard.exe"])
        key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(PUBLIC_KEY))
        key.verify(get(files["CafeGuard.exe.sig"]), tag.encode() + b"\n" + data)
        with open(new, "wb") as f:
            f.write(data)
        os.replace(exe, old)
        try:
            os.replace(new, exe)
        except OSError:
            os.replace(old, exe)
            raise
        subprocess.Popen([exe], env={**os.environ, "PYINSTALLER_RESET_ENVIRONMENT": "1"})
        return True
    except Exception:
        return False  # offline or bad release: keep running the current version

"""Private file storage (section 9: private bucket, signed links of 10 minutes or less, random names).

Development uses a local folder. The API serves it at /v1/files/{key} behind an HMAC-signed link,
so workers and browsers never get storage credentials. The S3 driver comes with the real engines.
"""

import hashlib
import hmac
import secrets
import time
from pathlib import Path
from urllib.parse import urlencode

from app.config import get_settings

MAX_LINK_SECONDS = 600


def new_key(prefix: str, suffix: str = ".wav") -> str:
    return f"{prefix}/{secrets.token_urlsafe(18)}{suffix}"


def _sign(method: str, key: str, expires: int) -> str:
    msg = f"{method}\n{key}\n{expires}".encode()
    return hmac.new(get_settings().storage_signing_key.encode(), msg, hashlib.sha256).hexdigest()


def signed_url(method: str, key: str, seconds: int = MAX_LINK_SECONDS) -> str:
    expires = int(time.time()) + min(seconds, MAX_LINK_SECONDS)
    query = urlencode({"expires": expires, "sig": _sign(method, key, expires)})
    return f"{get_settings().api_url}/v1/files/{key}?{query}"


def check(method: str, key: str, expires: int, sig: str) -> bool:
    if expires < time.time() or expires > time.time() + MAX_LINK_SECONDS + 5:
        return False
    return hmac.compare_digest(_sign(method, key, expires), sig)


def path_for(key: str) -> Path:
    root = Path(get_settings().storage_dir).resolve()
    p = (root / key).resolve()
    if root not in p.parents:
        raise ValueError("bad key")
    return p


def exists(key: str) -> bool:
    return path_for(key).is_file()


def size(key: str) -> int:
    return path_for(key).stat().st_size


def delete(key: str) -> None:
    path_for(key).unlink(missing_ok=True)


def all_keys() -> list[str]:
    root = Path(get_settings().storage_dir).resolve()
    return [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()] if root.exists() else []

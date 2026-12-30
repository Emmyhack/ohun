"""Browser requests carry a short-lived JWT from Better Auth's JWT plugin (section 5).

FastAPI checks it against the published key set and takes the user id from `sub`.
"""

import time

import httpx
import jwt
from fastapi import Request

from app.config import get_settings
from app.errors import ApiError

_ALGORITHMS = ["EdDSA", "ES256", "RS256", "PS256"]
_CACHE_SECONDS = 300


class KeySet:
    def __init__(self) -> None:
        self._keys: dict[str, jwt.PyJWK] = {}
        self._fetched = 0.0

    def set(self, jwks: dict) -> None:
        self._keys = {k["kid"]: jwt.PyJWK(k) for k in jwks["keys"]}
        self._fetched = time.monotonic()

    async def get(self, kid: str) -> jwt.PyJWK | None:
        stale = time.monotonic() - self._fetched > _CACHE_SECONDS
        if kid not in self._keys or stale:
            async with httpx.AsyncClient(timeout=5) as client:
                r = await client.get(get_settings().jwks_url)
                r.raise_for_status()
                self.set(r.json())
        return self._keys.get(kid)


keyset = KeySet()


async def current_user(request: Request) -> str:
    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise ApiError("UNAUTHENTICATED", 401)
    token = header[7:]
    s = get_settings()
    try:
        kid = jwt.get_unverified_header(token).get("kid", "")
        key = await keyset.get(kid)
        if key is None:
            raise ApiError("UNAUTHENTICATED", 401)
        claims = jwt.decode(token, key=key, algorithms=_ALGORITHMS, audience=s.audience, issuer=s.issuer,
                            options={"require": ["sub", "exp"]})
    except (jwt.PyJWTError, httpx.HTTPError):
        raise ApiError("UNAUTHENTICATED", 401) from None
    return str(claims["sub"])

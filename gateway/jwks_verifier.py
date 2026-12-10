import time
from typing import Any, Dict, Optional

import httpx
from jose import JWTError, jwt


class AsyncJwksVerifier:
    """Fetches, caches, and cryptographically verifies RS256 OIDC JWTs against Identity Provider JWKS."""

    def __init__(self, jwks_url: str, issuer: str, audience: str, ttl_seconds: int = 300):
        self.jwks_url = jwks_url
        self.issuer = issuer
        self.audience = audience
        self.ttl_seconds = ttl_seconds
        self._cached_jwks: Optional[dict] = None
        self._cached_at: float = 0.0

    async def _get_jwks(self, client: httpx.AsyncClient, force_refresh: bool = False) -> dict:
        now = time.monotonic()
        if not force_refresh and self._cached_jwks and (now - self._cached_at) < self.ttl_seconds:
            return self._cached_jwks
        res = await client.get(self.jwks_url, timeout=3.0)
        res.raise_for_status()
        self._cached_jwks = res.json()
        self._cached_at = now
        return self._cached_jwks

    async def verify(self, client: httpx.AsyncClient, token: str) -> Dict[str, Any]:
        try:
            header = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise ValueError("Malformed JWT header") from exc

        if header.get("alg") != "RS256":
            raise ValueError("Unsupported JWT algorithm; RS256 required")

        kid = header.get("kid")
        jwks = await self._get_jwks(client, force_refresh=False)
        if kid and not any(k.get("kid") == kid for k in jwks.get("keys", [])):
            # Key rotation fallback: refresh JWKS once
            jwks = await self._get_jwks(client, force_refresh=True)

        try:
            claims = jwt.decode(
                token,
                jwks,
                algorithms=["RS256"],
                audience=self.audience,
                issuer=self.issuer,
            )
            if claims.get("type") != "access":
                raise JWTError("Invalid token type")
            return claims
        except JWTError as exc:
            raise ValueError("Invalid or expired RS256 token") from exc

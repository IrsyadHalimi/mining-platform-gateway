import base64
import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from typing import Any, Dict

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import JWTError, jwt
from passlib.context import CryptContext

from app.core.config import get_settings

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def _int_to_base64url(val: int) -> str:
    byte_len = (val.bit_length() + 7) // 8
    return base64.urlsafe_b64encode(val.to_bytes(byte_len, "big")).rstrip(b"=").decode("ascii")


@lru_cache
def get_rsa_keypair() -> dict:
    """
    Loads or auto-generates an RSA-2048 keypair for RS256 OIDC JWT signing
    and exposes its RFC 7517 JWK representation with deterministic kid.
    """
    settings = get_settings()
    kdir = settings.keys_path
    kdir.mkdir(parents=True, exist_ok=True)
    priv_file = kdir / "private.pem"
    pub_file = kdir / "public.pem"

    if priv_file.exists() and pub_file.exists():
        private_key = serialization.load_pem_private_key(priv_file.read_bytes(), password=None)
        public_key = private_key.public_key()
    else:
        private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        public_key = private_key.public_key()
        priv_file.write_bytes(
            private_key.private_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PrivateFormat.PKCS8,
                encryption_algorithm=serialization.NoEncryption(),
            )
        )
        pub_file.write_bytes(
            public_key.public_bytes(
                encoding=serialization.Encoding.PEM,
                format=serialization.PublicFormat.SubjectPublicKeyInfo,
            )
        )

    private_pem = priv_file.read_text(encoding="utf-8")
    public_pem = pub_file.read_text(encoding="utf-8")
    pub_numbers = public_key.public_numbers()
    kid = "mp-" + hashlib.sha256(public_pem.encode("utf-8")).hexdigest()[:12]

    jwk = {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _int_to_base64url(pub_numbers.n),
        "e": _int_to_base64url(pub_numbers.e),
    }
    return {
        "kid": kid,
        "private_pem": private_pem,
        "public_pem": public_pem,
        "jwk": jwk,
    }


def get_jwks_document() -> dict:
    kp = get_rsa_keypair()
    return {"keys": [kp["jwk"]]}


def create_rs256_access_token(subject: str, claims: Dict[str, Any]) -> str:
    settings = get_settings()
    kp = get_rsa_keypair()
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=settings.access_token_expire_minutes)
    payload: Dict[str, Any] = {
        "sub": subject,
        "iss": settings.issuer_url,
        "aud": settings.jwt_audience,
        "iat": int(now.timestamp()),
        "exp": int(expire.timestamp()),
        "type": "access",
        **claims,
    }
    return jwt.encode(
        payload,
        kp["private_pem"],
        algorithm="RS256",
        headers={"kid": kp["kid"], "typ": "JWT"},
    )


def decode_rs256_access_token(token: str) -> Dict[str, Any]:
    settings = get_settings()
    kp = get_rsa_keypair()
    try:
        payload = jwt.decode(
            token,
            kp["public_pem"],
            algorithms=["RS256"],
            audience=settings.jwt_audience,
            issuer=settings.issuer_url,
        )
        if payload.get("type") != "access":
            raise JWTError("Invalid token type")
        return payload
    except JWTError as exc:
        raise ValueError("Invalid or expired RS256 access token") from exc


def generate_refresh_token() -> str:
    return secrets.token_urlsafe(48)


def hash_refresh_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()

from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
import threading
from typing import List, Optional

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from sqlalchemy import or_
from sqlalchemy.orm import Session, joinedload

from app.core.config import get_settings
from app.core.security import (
    create_rs256_access_token,
    decode_rs256_access_token,
    generate_refresh_token,
    get_jwks_document,
    get_rsa_keypair,
    hash_password,
    hash_refresh_token,
    verify_password,
)
from app.db.models import (
    Base,
    Department,
    Permission,
    RefreshToken,
    Role,
    RolePermission,
    Site,
    User,
    UserRole,
    engine,
    get_db,
)

from app.services.event_subscriber import start_identity_event_subscriber

settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop_evt = threading.Event()
    start_identity_event_subscriber(stop_evt)
    try:
        yield
    finally:
        stop_evt.set()


app = FastAPI(title=settings.app_name, version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Ensure RSA keypair & schema exist at startup
get_rsa_keypair()
Base.metadata.create_all(bind=engine)

bearer = HTTPBearer(auto_error=False)


class LoginReq(BaseModel):
    email: str = Field(min_length=3, max_length=160)
    password: str = Field(min_length=1)


class RefreshReq(BaseModel):
    refresh_token: str


class UserCreateReq(BaseModel):
    employee_code: str = Field(min_length=2, max_length=40)
    full_name: str = Field(min_length=2, max_length=140)
    email: str = Field(min_length=3, max_length=160)
    phone: Optional[str] = None
    position_title: Optional[str] = None
    password: str = Field(min_length=6, max_length=100)
    site_id: Optional[str] = None
    department_id: Optional[str] = None
    role_ids: List[str] = []


class UserUpdateReq(BaseModel):
    full_name: Optional[str] = None
    phone: Optional[str] = None
    position_title: Optional[str] = None
    password: Optional[str] = Field(default=None, min_length=6, max_length=100)
    site_id: Optional[str] = None
    department_id: Optional[str] = None
    is_active: Optional[bool] = None
    role_ids: Optional[List[str]] = None


def _load_user(db: Session, user_id: str) -> Optional[User]:
    return (
        db.query(User)
        .options(
            joinedload(User.site),
            joinedload(User.department),
            joinedload(User.supervisor),
            joinedload(User.user_roles).joinedload(UserRole.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission),
        )
        .filter(User.id == user_id)
        .first()
    )


def _serialize_user(u: User) -> dict:
    roles = []
    perms = set()
    for ur in u.user_roles or []:
        if ur.role:
            roles.append({"id": ur.role.id, "code": ur.role.code, "name": ur.role.name})
            for rp in ur.role.role_permissions or []:
                if rp.permission:
                    perms.add(rp.permission.code)
    return {
        "id": u.id,
        "employee_code": u.employee_code,
        "full_name": u.full_name,
        "email": u.email,
        "phone": u.phone,
        "position_title": u.position_title,
        "company_name": u.company_name,
        "site_id": u.site_id,
        "site_code": u.site.code if u.site else None,
        "site_name": u.site.name if u.site else None,
        "department_id": u.department_id,
        "department_code": u.department.code if u.department else None,
        "department_name": u.department.name if u.department else None,
        "supervisor_id": u.supervisor_id,
        "supervisor_name": u.supervisor.full_name if u.supervisor else None,
        "is_active": u.is_active,
        "roles": roles,
        "permissions": sorted(perms),
    }


def _issue_tokens(db: Session, u: User) -> dict:
    ser = _serialize_user(u)
    claims = {
        "employee_code": ser["employee_code"],
        "email": ser["email"],
        "full_name": ser["full_name"],
        "position_title": ser["position_title"],
        "company_name": ser["company_name"],
        "site_code": ser["site_code"],
        "department_code": ser["department_code"],
        "roles": [r["code"] for r in ser["roles"]],
        "permissions": ser["permissions"],
    }
    access_token = create_rs256_access_token(u.id, claims)
    raw_refresh = generate_refresh_token()
    now = datetime.now(timezone.utc)
    db.add(
        RefreshToken(
            user_id=u.id,
            token_hash=hash_refresh_token(raw_refresh),
            expires_at=now + timedelta(days=settings.refresh_token_expire_days),
            created_at=now,
        )
    )
    db.commit()
    return {
        "access_token": access_token,
        "refresh_token": raw_refresh,
        "token_type": "bearer",
        "expires_in": settings.access_token_expire_minutes * 60,
        "user": ser,
    }


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if not creds or not creds.credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
    try:
        payload = decode_rs256_access_token(creds.credentials)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired SSO token.")
    user = _load_user(db, payload["sub"])
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User account is inactive.")
    return user


def require_admin(current_user: User = Depends(get_current_user)) -> User:
    ser = _serialize_user(current_user)
    if "*" in ser["permissions"] or "rbac:manage" in ser["permissions"]:
        return current_user
    raise HTTPException(status_code=403, detail="Platform Administrator permission required.")


# ─── OIDC DISCOVERY & JWKS (INDUSTRY STANDARD RFC 7517 / OIDC 1.0) ───────────

@app.get("/health")
def health():
    kp = get_rsa_keypair()
    return {"status": "ok", "service": settings.app_name, "alg": "RS256", "kid": kp["kid"]}


@app.get("/.well-known/openid-configuration")
def openid_configuration():
    iss = settings.issuer_url.rstrip("/")
    return {
        "issuer": iss,
        "jwks_uri": f"{iss}/.well-known/jwks.json",
        "token_endpoint": f"{iss}/api/v1/auth/login",
        "userinfo_endpoint": f"{iss}/api/v1/auth/me",
        "id_token_signing_alg_values_supported": ["RS256"],
        "subject_types_supported": ["public"],
    }


@app.get("/.well-known/jwks.json")
def jwks():
    return get_jwks_document()


# ─── CENTRALIZED SSO AUTH ENDPOINTS ──────────────────────────────────────────

@app.post("/api/v1/auth/login")
def sso_login(payload: LoginReq, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = (
        db.query(User)
        .options(
            joinedload(User.site),
            joinedload(User.department),
            joinedload(User.supervisor),
            joinedload(User.user_roles).joinedload(UserRole.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission),
        )
        .filter(User.email == email)
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
    if not user.is_active:
        raise HTTPException(status_code=403, detail="Your SSO account has been deactivated.")
    return _issue_tokens(db, user)


@app.post("/api/v1/auth/refresh")
def sso_refresh(payload: RefreshReq, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    now = datetime.now(timezone.utc)
    stored = (
        db.query(RefreshToken)
        .filter(RefreshToken.token_hash == token_hash, RefreshToken.revoked_at.is_(None))
        .first()
    )
    if not stored or stored.expires_at < now:
        raise HTTPException(status_code=401, detail="Refresh token is invalid or expired.")
    user = _load_user(db, stored.user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=401, detail="Account is inactive.")
    stored.revoked_at = now
    return _issue_tokens(db, user)


@app.post("/api/v1/auth/logout")
def sso_logout(payload: RefreshReq, db: Session = Depends(get_db)):
    token_hash = hash_refresh_token(payload.refresh_token)
    stored = db.query(RefreshToken).filter(RefreshToken.token_hash == token_hash).first()
    if stored and stored.revoked_at is None:
        stored.revoked_at = datetime.now(timezone.utc)
        db.commit()
    return {"message": "SSO session revoked."}


@app.get("/api/v1/auth/me")
def sso_me(current_user: User = Depends(get_current_user)):
    return _serialize_user(current_user)


# ─── CENTRALIZED DIRECTORY (ADMIN) ───────────────────────────────────────────

@app.get("/api/v1/users")
def list_users(
    search: Optional[str] = None,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    q = db.query(User).options(
        joinedload(User.site),
        joinedload(User.department),
        joinedload(User.supervisor),
        joinedload(User.user_roles).joinedload(UserRole.role).joinedload(Role.role_permissions).joinedload(RolePermission.permission),
    )
    if search:
        like = f"%{search.strip()}%"
        q = q.filter(or_(User.full_name.ilike(like), User.email.ilike(like), User.employee_code.ilike(like)))
    rows = q.order_by(User.full_name.asc()).all()
    return {"items": [_serialize_user(u) for u in rows], "total": len(rows)}


@app.post("/api/v1/users", status_code=201)
def create_user(
    payload: UserCreateReq,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    email = payload.email.strip().lower()
    ecode = payload.employee_code.strip().upper()
    if db.query(User).filter(or_(User.email == email, User.employee_code == ecode)).first():
        raise HTTPException(status_code=409, detail="Email or Employee ID already exists in Identity Directory.")
    u = User(
        employee_code=ecode,
        full_name=payload.full_name.strip(),
        email=email,
        phone=payload.phone,
        position_title=payload.position_title,
        password_hash=hash_password(payload.password),
        site_id=payload.site_id or None,
        department_id=payload.department_id or None,
        is_active=True,
    )
    db.add(u)
    db.flush()
    for rid in set(payload.role_ids):
        if db.query(Role).filter(Role.id == rid).first():
            db.add(UserRole(user_id=u.id, role_id=rid))
    db.commit()
    return _serialize_user(_load_user(db, u.id))


@app.patch("/api/v1/users/{user_id}")
def update_user(
    user_id: str,
    payload: UserUpdateReq,
    _: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    u = db.query(User).filter(User.id == user_id).first()
    if not u:
        raise HTTPException(status_code=404, detail="User not found.")
    data = payload.model_dump(exclude_unset=True)
    revoke = False
    if "full_name" in data and data["full_name"]:
        u.full_name = data["full_name"].strip()
    if "phone" in data:
        u.phone = data["phone"] or None
    if "position_title" in data:
        u.position_title = data["position_title"] or None
    if "site_id" in data:
        u.site_id = data["site_id"] or None
    if "department_id" in data:
        u.department_id = data["department_id"] or None
    if "is_active" in data and data["is_active"] is not None:
        u.is_active = data["is_active"]
        if not u.is_active:
            revoke = True
    if "password" in data and data["password"]:
        u.password_hash = hash_password(data["password"])
        revoke = True
    if "role_ids" in data and data["role_ids"] is not None:
        db.query(UserRole).filter(UserRole.user_id == u.id).delete()
        for rid in set(data["role_ids"]):
            if db.query(Role).filter(Role.id == rid).first():
                db.add(UserRole(user_id=u.id, role_id=rid))
    if revoke:
        now = datetime.now(timezone.utc)
        db.query(RefreshToken).filter(RefreshToken.user_id == u.id, RefreshToken.revoked_at.is_(None)).update(
            {"revoked_at": now}
        )
    db.commit()
    return _serialize_user(_load_user(db, u.id))


@app.get("/api/v1/directory/meta")
def directory_meta(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return {
        "sites": [{"id": s.id, "code": s.code, "name": s.name} for s in db.query(Site).order_by(Site.name).all()],
        "departments": [{"id": d.id, "code": d.code, "name": d.name} for d in db.query(Department).order_by(Department.name).all()],
        "roles": [{"id": r.id, "code": r.code, "name": r.name} for r in db.query(Role).order_by(Role.name).all()],
    }

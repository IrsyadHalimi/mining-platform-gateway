import asyncio
import json
import time
import uuid
from contextlib import asynccontextmanager

import httpx
import redis.asyncio as aioredis
from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from starlette.background import BackgroundTask
from pydantic import BaseModel

from gateway.config import ServiceSpec, get_settings
from gateway.jwks_verifier import AsyncJwksVerifier

ACCESS_COOKIE = "mp_access_token"
REFRESH_COOKIE = "mp_refresh_token"

HOP_BY_HOP_REQUEST = {
    "host",
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "cookie",
}

HOP_BY_HOP_RESPONSE = {
    "connection",
    "keep-alive",
    "proxy-authenticate",
    "proxy-authorization",
    "te",
    "trailers",
    "transfer-encoding",
    "upgrade",
    "content-length",
    "content-encoding",
    "access-control-allow-origin",
    "access-control-allow-credentials",
    "access-control-allow-methods",
    "access-control-allow-headers",
    "access-control-expose-headers",
}

settings = get_settings()
jwks_verifier = AsyncJwksVerifier(
    jwks_url=f"{settings.identity_url.rstrip('/')}/.well-known/jwks.json",
    issuer=settings.identity_issuer,
    audience=settings.identity_audience,
)


class BffLoginRequest(BaseModel):
    email: str
    password: str


def _set_bff_cookies(response: Response, access_token: str, refresh_token: str, max_age_access: int = 1800) -> None:
    dom = settings.cookie_domain.strip() or None
    response.set_cookie(
        key=ACCESS_COOKIE,
        value=access_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=dom,
        path="/",
        max_age=max_age_access,
    )
    response.set_cookie(
        key=REFRESH_COOKIE,
        value=refresh_token,
        httponly=True,
        secure=settings.cookie_secure,
        samesite=settings.cookie_samesite,
        domain=dom,
        path="/",
        max_age=7 * 24 * 3600,
    )


def _clear_bff_cookies(response: Response) -> None:
    dom = settings.cookie_domain.strip() or None
    response.delete_cookie(ACCESS_COOKIE, path="/", domain=dom)
    response.delete_cookie(REFRESH_COOKIE, path="/", domain=dom)


@asynccontextmanager
async def lifespan(app: FastAPI):
    timeout = httpx.Timeout(settings.proxy_timeout_seconds, connect=5.0)
    async with httpx.AsyncClient(timeout=timeout, follow_redirects=False) as client:
        app.state.http_client = client
        yield


app = FastAPI(title=settings.gateway_name, version="2.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[
        "X-Request-ID",
        "X-Gateway-Upstream",
        "X-Gateway-Latency-Ms",
        "X-Auth-Mode",
        "Content-Disposition",
    ],
)


@app.middleware("http")
async def correlation_and_timing_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or f"gw-{uuid.uuid4().hex[:12]}"
    request.state.request_id = req_id
    t0 = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 1)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Gateway-Latency-Ms"] = str(elapsed_ms)
    return response


# ─── BFF CENTRALIZED SSO ENDPOINTS (HttpOnly COOKIES — OWASP GOLD STANDARD) ──

@app.post("/auth/login")
async def bff_login(payload: BffLoginRequest, request: Request):
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        res = await client.post(
            f"{settings.identity_url.rstrip('/')}/api/v1/auth/login",
            json=payload.model_dump(),
            timeout=10.0,
        )
    except httpx.ConnectError:
        raise HTTPException(
            status_code=503,
            detail="Centralized Identity Provider (port 8008) is offline. Start it with start-all.cmd.",
        )

    if res.status_code != 200:
        detail = "Invalid email or password."
        try:
            detail = res.json().get("detail", detail)
        except Exception:
            pass
        raise HTTPException(status_code=res.status_code, detail=detail)

    data = res.json()
    out = JSONResponse(
        content={
            "authenticated": True,
            "auth_mode": "OIDC_RS256_BFF_HTTPONLY",
            "user": data["user"],
        }
    )
    _set_bff_cookies(out, data["access_token"], data["refresh_token"], data.get("expires_in", 1800))
    return out


@app.post("/auth/refresh")
async def bff_refresh(request: Request):
    raw_refresh = request.cookies.get(REFRESH_COOKIE)
    if not raw_refresh:
        raise HTTPException(status_code=401, detail="No active SSO refresh session.")
    client: httpx.AsyncClient = request.app.state.http_client
    try:
        res = await client.post(
            f"{settings.identity_url.rstrip('/')}/api/v1/auth/refresh",
            json={"refresh_token": raw_refresh},
            timeout=10.0,
        )
    except httpx.ConnectError:
        raise HTTPException(status_code=503, detail="Identity Provider is offline.")

    if res.status_code != 200:
        out = JSONResponse(status_code=401, content={"detail": "SSO session expired. Please sign in again."})
        _clear_bff_cookies(out)
        return out

    data = res.json()
    out = JSONResponse(content={"authenticated": True, "auth_mode": "OIDC_RS256_BFF_HTTPONLY", "user": data["user"]})
    _set_bff_cookies(out, data["access_token"], data["refresh_token"], data.get("expires_in", 1800))
    return out


@app.post("/auth/logout")
async def bff_logout(request: Request):
    raw_refresh = request.cookies.get(REFRESH_COOKIE)
    client: httpx.AsyncClient = request.app.state.http_client
    if raw_refresh:
        try:
            await client.post(
                f"{settings.identity_url.rstrip('/')}/api/v1/auth/logout",
                json={"refresh_token": raw_refresh},
                timeout=5.0,
            )
        except Exception:
            pass
    out = JSONResponse(content={"message": "Signed out across all applications (Single Logout)."})
    _clear_bff_cookies(out)
    return out


@app.get("/auth/me")
async def bff_me(request: Request):
    client: httpx.AsyncClient = request.app.state.http_client
    access_cookie = request.cookies.get(ACCESS_COOKIE)
    refresh_cookie = request.cookies.get(REFRESH_COOKIE)

    if access_cookie:
        try:
            # Cryptographically verify RS256 JWT via Identity Provider JWKS
            await jwks_verifier.verify(client, access_cookie)
            me_res = await client.get(
                f"{settings.identity_url.rstrip('/')}/api/v1/auth/me",
                headers={"Authorization": f"Bearer {access_cookie}"},
                timeout=5.0,
            )
            if me_res.status_code == 200:
                return {"authenticated": True, "auth_mode": "OIDC_RS256_BFF_HTTPONLY", "user": me_res.json()}
        except Exception:
            pass

    # Silent cookie refresh fallback if access cookie expired
    if refresh_cookie:
        try:
            ref = await client.post(
                f"{settings.identity_url.rstrip('/')}/api/v1/auth/refresh",
                json={"refresh_token": refresh_cookie},
                timeout=8.0,
            )
            if ref.status_code == 200:
                data = ref.json()
                out = JSONResponse(
                    content={"authenticated": True, "auth_mode": "OIDC_RS256_BFF_HTTPONLY", "user": data["user"]}
                )
                _set_bff_cookies(out, data["access_token"], data["refresh_token"], data.get("expires_in", 1800))
                return out
        except Exception:
            pass

    raise HTTPException(status_code=401, detail="Not authenticated via SSO.")


# ─── GATEWAY HEALTH & SERVICE REGISTRY ───────────────────────────────────────

@app.get("/health")
def gateway_self_health():
    return {
        "status": "ok",
        "service": settings.gateway_name,
        "auth_standard": "OIDC RS256 JWKS + BFF HttpOnly Cookie",
        "registered_services": len(settings.get_services()),
    }


@app.get("/gateway/services")
def list_registered_services():
    return {"items": [s.model_dump() for s in settings.get_services()]}


async def _probe_service(client: httpx.AsyncClient, svc: ServiceSpec) -> dict:
    url = f"{svc.backend_url}{svc.health_path}"
    t0 = time.perf_counter()
    try:
        res = await client.get(url, timeout=2.5)
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        is_up = 200 <= res.status_code < 400
        return {
            **svc.model_dump(),
            "status": "UP" if is_up else "DEGRADED",
            "http_status": res.status_code,
            "latency_ms": latency_ms,
        }
    except Exception:
        latency_ms = round((time.perf_counter() - t0) * 1000, 1)
        return {
            **svc.model_dump(),
            "status": "DOWN",
            "http_status": None,
            "latency_ms": latency_ms,
        }


@app.get("/gateway/health")
async def aggregated_health(request: Request):
    client: httpx.AsyncClient = request.app.state.http_client
    services = settings.get_services()

    # Probe Identity Provider + all 7 domain microservices concurrently
    async def _probe_idp():
        t0 = time.perf_counter()
        try:
            res = await client.get(f"{settings.identity_url.rstrip('/')}/health", timeout=2.5)
            return {
                "status": "UP" if res.status_code == 200 else "DEGRADED",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "url": settings.identity_url,
                "details": res.json() if res.status_code == 200 else None,
            }
        except Exception:
            return {"status": "DOWN", "latency_ms": round((time.perf_counter() - t0) * 1000, 1), "url": settings.identity_url}

    async def _probe_redis():
        t0 = time.perf_counter()
        r = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
        try:
            pong = await r.ping()
            hist_len = await r.llen(settings.event_history_key)
            return {
                "status": "UP" if pong else "DEGRADED",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "url": settings.redis_url,
                "events_logged": hist_len,
            }
        except Exception:
            return {
                "status": "DOWN",
                "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                "url": settings.redis_url,
                "events_logged": 0,
            }
        finally:
            await r.aclose()

    idp_status, redis_status, results = await asyncio.gather(
        _probe_idp(),
        _probe_redis(),
        asyncio.gather(*[_probe_service(client, s) for s in services]),
    )
    up_count = sum(1 for r in results if r["status"] == "UP")
    return {
        "gateway": "UP",
        "auth_standard": "OIDC RS256 JWKS + BFF HttpOnly Cookie",
        "identity_provider": idp_status,
        "redis_event_bus": redis_status,
        "total_services": len(results),
        "up_count": up_count,
        "down_count": len(results) - up_count,
        "services": results,
    }


EVENT_CATALOG = [
    {
        "channel": "mining:stream:events (type recruitment.candidate.hired)",
        "publisher": "TalentFlow (recruitment-app) via transactional outbox",
        "subscribers": ["Identity Provider (auto SSO user)", "CampFlow (auto NEW_HIRE Mess Booking)", "MinePass (auto Induction Mine Permit)"],
        "delivery": "at-least-once, consumer inbox dedup, DLQ after 5 attempts",
    },
    {
        "channel": "mining:events:leave.request.approved",
        "publisher": "RosterFlow (leave-app)",
        "subscribers": ["CampFlow (auto CHECKED_OUT active mess room & cancel overlapping meals)"],
    },
    {
        "channel": "mining:events:leave.return.confirmed",
        "publisher": "RosterFlow (leave-app)",
        "subscribers": ["CampFlow (auto ROSTER_ON Mess Booking for returning employee)"],
    },
    {
        "channel": "mining:events:ftw.status.updated",
        "publisher": "SafeFit (fit-to-work-app)",
        "subscribers": ["MinePass (auto SUSPEND SIMPER/KIMPER if UNFIT; auto RESTORE when CLEARED/FIT)"],
    },
    {
        "channel": "mining:events:hazard.critical.reported",
        "publisher": "HazardFlow (hazard-report-app)",
        "subscribers": ["Gateway & Unified Portal (live HSE safety alert feed)"],
    },
]


@app.get("/gateway/events")
async def get_recent_events(limit: int = Query(default=25, ge=1, le=100)):
    r = aioredis.from_url(settings.redis_url, decode_responses=True, socket_connect_timeout=1.5, socket_timeout=1.5)
    try:
        raw_items = await r.lrange(settings.event_history_key, 0, limit - 1)
        items = []
        for raw in raw_items:
            try:
                items.append(json.loads(raw))
            except Exception:
                continue
        return {
            "redis_status": "UP",
            "redis_url": settings.redis_url,
            "total_returned": len(items),
            "channels": EVENT_CATALOG,
            "items": items,
        }
    except Exception as exc:
        return {
            "redis_status": "DOWN",
            "redis_url": settings.redis_url,
            "error": str(exc),
            "total_returned": 0,
            "channels": EVENT_CATALOG,
            "items": [],
        }
    finally:
        await r.aclose()


# ─── REVERSE PROXY WITH BFF COOKIE -> RS256 BEARER INJECTION ──────────────────

@app.api_route(
    "/svc/{slug}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS"],
)
async def reverse_proxy(slug: str, path: str, request: Request):
    slug_l = slug.lower()
    if slug_l == "identity":
        target_base = settings.identity_url.rstrip("/")
        svc_name = "Centralized Identity Provider"
        svc_port = 8008
    else:
        svc_map = settings.service_map()
        svc = svc_map.get(slug_l)
        if not svc:
            return JSONResponse(
                status_code=404,
                content={"detail": f"Unknown microservice '{slug}'. Valid services: {', '.join(svc_map.keys())}, identity."},
            )
        target_base = svc.backend_url
        svc_name = f"{svc.name} ({svc.brand})"
        svc_port = svc.backend_port

    target_url = f"{target_base}/{path.lstrip('/')}"
    if request.url.query:
        target_url = f"{target_url}?{request.url.query}"

    forward_headers = {
        k: v for k, v in request.headers.items() if k.lower() not in HOP_BY_HOP_REQUEST
    }
    forward_headers["X-Request-ID"] = getattr(request.state, "request_id", uuid.uuid4().hex[:12])
    forward_headers["X-Forwarded-Prefix"] = f"/svc/{slug_l}"
    if request.client:
        forward_headers["X-Forwarded-For"] = request.client.host

    client: httpx.AsyncClient = request.app.state.http_client
    auth_mode = "anonymous"
    refreshed_tokens = None

    # BFF Pattern: if browser didn't send Authorization header, inject RS256 JWT from HttpOnly cookie!
    has_auth_hdr = any(k.lower() == "authorization" for k in forward_headers)
    if not has_auth_hdr:
        access_cookie = request.cookies.get(ACCESS_COOKIE)
        refresh_cookie = request.cookies.get(REFRESH_COOKIE)
        if access_cookie:
            try:
                await jwks_verifier.verify(client, access_cookie)
                forward_headers["Authorization"] = f"Bearer {access_cookie}"
                auth_mode = "sso-bff-cookie"
            except ValueError:
                # Access cookie expired -> try silent refresh via Identity Provider
                if refresh_cookie:
                    try:
                        ref = await client.post(
                            f"{settings.identity_url.rstrip('/')}/api/v1/auth/refresh",
                            json={"refresh_token": refresh_cookie},
                            timeout=8.0,
                        )
                        if ref.status_code == 200:
                            refreshed_tokens = ref.json()
                            forward_headers["Authorization"] = f"Bearer {refreshed_tokens['access_token']}"
                            auth_mode = "sso-bff-refreshed"
                    except Exception:
                        pass
        elif refresh_cookie:
            try:
                ref = await client.post(
                    f"{settings.identity_url.rstrip('/')}/api/v1/auth/refresh",
                    json={"refresh_token": refresh_cookie},
                    timeout=8.0,
                )
                if ref.status_code == 200:
                    refreshed_tokens = ref.json()
                    forward_headers["Authorization"] = f"Bearer {refreshed_tokens['access_token']}"
                    auth_mode = "sso-bff-refreshed"
            except Exception:
                pass
    else:
        auth_mode = "bearer-header"

    body = await request.body()

    try:
        # stream=True: the upstream body is passed on in chunks instead of being held in memory,
        # so large files (videos) and HTTP Range requests work
        upstream = await client.send(
            client.build_request(
                method=request.method,
                url=target_url,
                headers=forward_headers,
                content=body if body else None,
            ),
            stream=True,
        )
    except httpx.ConnectError:
        return JSONResponse(
            status_code=503,
            content={
                "detail": f"Microservice '{svc_name}' is currently offline on port {svc_port}. Start it via start-all.cmd.",
                "service": slug_l,
                "expected_port": svc_port,
            },
        )
    except httpx.TimeoutException:
        return JSONResponse(
            status_code=504,
            content={"detail": f"Microservice '{svc_name}' timed out.", "service": slug_l},
        )

    resp_headers = {
        k: v for k, v in upstream.headers.items() if k.lower() not in HOP_BY_HOP_RESPONSE
    }
    if "content-length" in upstream.headers and "content-encoding" not in upstream.headers:
        resp_headers["content-length"] = upstream.headers["content-length"]  # exact size: lets the browser show progress
    resp_headers["X-Gateway-Upstream"] = slug_l
    resp_headers["X-Auth-Mode"] = auth_mode

    out = StreamingResponse(
        upstream.aiter_bytes(),  # decoded body, so headers always match the bytes sent
        status_code=upstream.status_code,
        headers=resp_headers,
        background=BackgroundTask(upstream.aclose),
    )
    if refreshed_tokens:
        _set_bff_cookies(
            out,
            refreshed_tokens["access_token"],
            refreshed_tokens["refresh_token"],
            refreshed_tokens.get("expires_in", 1800),
        )
    return out

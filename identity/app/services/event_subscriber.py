"""Identity consumes `recruitment.candidate.hired` and provisions the SSO account for the new hire.

Runs as a consumer group on the Redis Stream: each hire is applied once, failures are retried and
poison events go to the DLQ. See mining-platform-events for the delivery guarantees.
"""

import logging
import os
import threading
import uuid
from typing import Any, Dict

from mining_events import StreamConsumer
from sqlalchemy import or_

from app.core.security import hash_password
from app.db.models import Department, EventInbox, Role, SessionLocal, Site, User, UserRole

log = logging.getLogger("identity.event_subscriber")

GROUP = "identity-service"
HIRED_EVENT = "recruitment.candidate.hired"
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")


def _handle_candidate_hired(env: Dict[str, Any], db) -> None:
    payload: Dict[str, Any] = env.get("data") or {}
    email = (payload.get("email") or "").strip().lower()
    full_name = (payload.get("full_name") or "").strip()
    if not email and not full_name:
        return

    emp_code = (payload.get("employee_code") or "").strip().upper()
    if not emp_code:
        emp_code = f"NEW-{uuid.uuid4().hex[:5].upper()}"
    if not email:
        email = f"{emp_code.lower()}@mining.co.id"

    existing = db.query(User).filter(or_(User.email == email, User.employee_code == emp_code)).first()
    if existing:
        log.info("Identity user already exists for %s (%s)", email, existing.employee_code)
        return

    site = db.query(Site).filter(Site.code == payload.get("site_code")).first() if payload.get("site_code") else None
    if not site:
        site = db.query(Site).first()
    dept = db.query(Department).filter(Department.code == payload.get("department_code")).first() if payload.get("department_code") else None
    if not dept:
        dept = db.query(Department).first()

    u = User(
        employee_code=emp_code,
        full_name=full_name or email,
        email=email,
        phone=payload.get("phone"),
        position_title=payload.get("position_title") or "Site Employee",
        password_hash=hash_password("password123"),  # TODO: force a reset on first login
        site_id=site.id if site else None,
        department_id=dept.id if dept else None,
        is_active=True,
    )
    db.add(u)
    db.flush()

    emp_role = db.query(Role).filter(Role.code == "EMPLOYEE").first()
    if emp_role:
        db.add(UserRole(user_id=u.id, role_id=emp_role.id))
    # No commit here: the consumer commits the account and its inbox row together.
    log.info("Provisioning SSO identity for new hire %s (%s)", u.full_name, u.email)


def start_identity_event_subscriber(stop_event: threading.Event) -> threading.Thread:
    consumer = StreamConsumer(
        group=GROUP,
        consumer_name=f"identity-{os.getpid()}",
        session_factory=SessionLocal,
        inbox_model=EventInbox,
        handlers={HIRED_EVENT: _handle_candidate_hired},
        redis_url=REDIS_URL,
        stop_event=stop_event,
    )
    t = threading.Thread(target=consumer.run_forever, name="stream-identity", daemon=True)
    t.start()
    log.info("Identity consumer group %s started", GROUP)
    return t

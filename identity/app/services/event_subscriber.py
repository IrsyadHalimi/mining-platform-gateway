import logging
import threading
import uuid
from typing import Any, Dict

from sqlalchemy import or_

from app.core.event_bus import publish_event, start_event_subscriber
from app.core.security import hash_password
from app.db.models import Department, Role, SessionLocal, Site, User, UserRole

log = logging.getLogger("identity.event_subscriber")


def _handle_candidate_hired(payload: Dict[str, Any]) -> None:
    email = (payload.get("email") or "").strip().lower()
    full_name = (payload.get("full_name") or "").strip()
    if not email and not full_name:
        return

    db = SessionLocal()
    try:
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
            password_hash=hash_password("password123"),
            site_id=site.id if site else None,
            department_id=dept.id if dept else None,
            is_active=True,
        )
        db.add(u)
        db.flush()

        emp_role = db.query(Role).filter(Role.code == "EMPLOYEE").first()
        if emp_role:
            db.add(UserRole(user_id=u.id, role_id=emp_role.id))
        db.commit()
        log.info("Auto-provisioned SSO Identity account for new hire %s (%s)", u.full_name, u.email)

        publish_event(
            "identity.user.provisioned",
            source="identity-service",
            payload={
                "employee_code": u.employee_code,
                "full_name": u.full_name,
                "email": u.email,
                "role": "EMPLOYEE",
                "trigger_ref": payload.get("application_number") or payload.get("offer_number"),
            },
        )
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def handle_identity_event(event_type: str, envelope: Dict[str, Any]) -> None:
    if event_type == "recruitment.candidate.hired":
        _handle_candidate_hired(envelope.get("payload") or {})


def start_identity_event_subscriber(stop_event: threading.Event) -> threading.Thread:
    return start_event_subscriber(
        event_types=["recruitment.candidate.hired"],
        handler=handle_identity_event,
        stop_event=stop_event,
        service_name="identity-service",
    )

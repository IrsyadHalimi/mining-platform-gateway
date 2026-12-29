from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import (
    Base,
    Department,
    Permission,
    Role,
    RolePermission,
    SessionLocal,
    Site,
    User,
    UserRole,
    engine,
)

# Consolidated permissions across all 7 microservices
PERMISSIONS = [
    ("*", "global", "Platform super-administrator wildcard"),
    ("dashboard:view", "global", "View operational dashboards"),
    ("master:manage", "global", "Manage operational master data"),
    ("rbac:manage", "global", "Manage users, passwords, and roles"),
    # Oil & Grease
    ("usage:create", "oil", "Record oil & grease usage"),
    ("usage:view_all", "oil", "View all site oil & grease logs"),
    ("stock:manage", "oil", "Manage oil & grease warehouse stock"),
    # Leave / Roster
    ("leave:create", "leave", "Submit leave/roster flight requests"),
    ("leave:approve", "leave", "Approve leave requests"),
    ("leave:view_all", "leave", "View all leave requests"),
    # Hazard Report
    ("hazard:create", "hazard", "Submit HSE hazard reports"),
    ("hazard:view_all", "hazard", "View all site hazard reports"),
    ("hazard:action", "hazard", "Resolve hazard reports as Area PIC"),
    ("hazard:verify", "hazard", "Verify & close hazard reports (HSE/HRGA)"),
    # Camp & Catering
    ("mess:book", "camp", "Book mess rooms"),
    ("mess:view_all", "camp", "View all mess bookings"),
    ("mess:manage", "camp", "Assign beds and check-in/out mess"),
    ("catering:book", "camp", "Book shift meal boxes"),
    ("catering:view_all", "camp", "View catering orders"),
    ("catering:manage", "camp", "Manage catering prep sheets"),
    ("vehicle:book", "camp", "Request Light Vehicles (LV)"),
    ("vehicle:view_all", "camp", "View all LV requests"),
    ("vehicle:manage", "camp", "Approve & dispatch Light Vehicles"),
    # Recruitment
    ("mpr:create", "recruitment", "Create Manpower Requests (MPR)"),
    ("mpr:view_all", "recruitment", "View all MPRs"),
    ("mpr:approve", "recruitment", "Approve/reject MPRs"),
    ("cv:upload", "recruitment", "Bulk upload CVs for bilingual OCR matching"),
    ("cv:view_all", "recruitment", "View all candidates"),
    ("pipeline:manage", "recruitment", "Advance recruitment pipeline stages"),
    ("interview:evaluate", "recruitment", "Evaluate candidate interviews"),
    ("offer:manage", "recruitment", "Draft, send & manage offering letters"),
    # Fit-To-Work
    ("ftw:submit", "ftw", "Submit daily randomized Fit-To-Work check"),
    ("ftw:view_team", "ftw", "View team Fit-To-Work status & missing checks"),
    ("ftw:view_all", "ftw", "View all site Fit-To-Work checks"),
    ("ftw:review", "ftw", "Review UNFIT/OBSERVATION FTW cases"),
    ("ftw:master_manage", "ftw", "Manage FTW master Q&A bank & randomization"),
    # Permit / SIMPER / KIMPER
    ("card:create", "permit", "Request Mine Permit / SIMPER / KIMPER card"),
    ("card:view_all", "permit", "View all permit cards"),
    ("card:issue", "permit", "Upload photos & print permit cards"),
    ("card:approve", "permit", "Approve, issue, suspend or revoke permit cards"),
    ("template:manage", "permit", "Customize CR80 card templates & units"),
    # Fuel Management (FIMCS)
    ("fuel:view", "fuel", "View FIMCS fuel transactions and photos"),
    ("fuel:create", "fuel", "Create OFI/GRV/TFI/TFO fuel transactions"),
    ("fuel:edit", "fuel", "Edit fuel transaction details"),
    ("fuel:delete", "fuel", "Delete fuel transactions"),
    ("fuel:validate", "fuel", "Validate fuel screening & AI meter overrides"),
    ("fuel:report", "fuel", "View and export FIMCS multi-station fuel reports"),
    ("fuel:ai_read", "fuel", "Run YOLOv8 + CRNN Flowmeter & HM AI reader"),
]

ROLES = {
    "PLATFORM_ADMIN": ("Platform Administrator", "Full SSO access across all 7 mining apps", ["*"]),
    "HSE_MANAGER": (
        "HSE Manager / KTT",
        "HSE safety oversight across Hazard, Fit-To-Work & Permit/SIMPER/KIMPER",
        [
            "dashboard:view",
            "hazard:create", "hazard:view_all", "hazard:action", "hazard:verify",
            "ftw:submit", "ftw:view_team", "ftw:view_all", "ftw:review", "ftw:master_manage",
            "card:create", "card:view_all", "card:issue", "card:approve", "template:manage",
            "mess:book", "catering:book", "vehicle:book", "leave:create",
        ],
    ),
    "HRGA_MANAGER": (
        "HRGA Manager",
        "HR, Recruitment, Leave, Camp & Catering management",
        [
            "dashboard:view",
            "mpr:create", "mpr:view_all", "mpr:approve", "cv:upload", "cv:view_all", "pipeline:manage", "offer:manage",
            "leave:create", "leave:approve", "leave:view_all",
            "mess:book", "mess:view_all", "mess:manage", "catering:book", "catering:view_all", "catering:manage",
            "vehicle:book", "vehicle:view_all", "vehicle:manage",
            "hazard:create", "hazard:view_all", "hazard:verify",
            "ftw:submit", "ftw:view_team", "card:create", "card:view_all",
        ],
    ),
    "HRD_RECRUITER": (
        "HRD Recruiter",
        "Recruitment bulk CV OCR, pipeline & offering letters + employee self-service",
        [
            "dashboard:view",
            "mpr:view_all", "cv:upload", "cv:view_all", "pipeline:manage", "offer:manage",
            "ftw:submit", "hazard:create", "leave:create", "mess:book", "catering:book", "card:create",
        ],
    ),
    "SUPERIOR": (
        "Operations / Plant Superior",
        "Team supervisor across Fit-To-Work, MPR, Hazard PIC & Leave",
        [
            "dashboard:view",
            "ftw:submit", "ftw:view_team", "ftw:review",
            "mpr:create", "interview:evaluate",
            "hazard:create", "hazard:action", "hazard:view_all",
            "leave:create", "leave:approve",
            "mess:book", "catering:book", "vehicle:book", "card:create", "usage:create",
            "fuel:view", "fuel:report", "fuel:validate", "fuel:ai_read",
        ],
    ),
    "PERMIT_OFFICER": (
        "Permit & Camp Officer",
        "Issues Mine Permit/SIMPER/KIMPER cards and manages Camp/Catering",
        [
            "dashboard:view",
            "card:create", "card:view_all", "card:issue",
            "mess:book", "mess:view_all", "mess:manage",
            "catering:book", "catering:view_all", "catering:manage",
            "vehicle:book", "vehicle:view_all", "vehicle:manage",
            "ftw:submit", "hazard:create", "leave:create",
        ],
    ),
    "EMPLOYEE": (
        "Employee",
        "Standard employee self-service across all 7 operational apps",
        [
            "ftw:submit", "hazard:create", "leave:create",
            "mess:book", "catering:book", "vehicle:book",
            "card:create", "usage:create", "fuel:view", "fuel:create", "fuel:ai_read",
        ],
    ),
}


def seed_identity(db: Session) -> None:
    sites_spec = [
        ("SITE-KLM", "Kalimantan Main Pit", "East Kalimantan"),
        ("SITE-SUL", "Sulawesi Nickel Site", "Central Sulawesi"),
        ("HQ-JKT", "Jakarta Head Office", "DKI Jakarta"),
    ]
    sites_map = {}
    for code, name, region in sites_spec:
        obj = db.query(Site).filter(Site.code == code).first()
        if not obj:
            obj = Site(code=code, name=name, region=region)
            db.add(obj)
            db.flush()
        sites_map[code] = obj

    depts_spec = [
        ("OPS", "Mining Operations"),
        ("PLANT", "Plant & Heavy Equipment"),
        ("HSE", "Health, Safety & Environment"),
        ("HRGA", "HR & General Affairs"),
    ]
    depts_map = {}
    for code, name in depts_spec:
        obj = db.query(Department).filter(Department.code == code).first()
        if not obj:
            obj = Department(code=code, name=name)
            db.add(obj)
            db.flush()
        depts_map[code] = obj

    perm_map = {}
    for code, mod, desc in PERMISSIONS:
        p = db.query(Permission).filter(Permission.code == code).first()
        if not p:
            p = Permission(code=code, module=mod, description=desc)
            db.add(p)
            db.flush()
        perm_map[code] = p

    role_map = {}
    for rcode, (rname, rdesc, pcodes) in ROLES.items():
        r = db.query(Role).filter(Role.code == rcode).first()
        if not r:
            r = Role(code=rcode, name=rname, description=rdesc, is_system=True)
            db.add(r)
            db.flush()
        existing = {
            rp.permission_id for rp in db.query(RolePermission).filter(RolePermission.role_id == r.id).all()
        }
        for pc in pcodes:
            if perm_map[pc].id not in existing:
                db.add(RolePermission(role_id=r.id, permission_id=perm_map[pc].id))
        role_map[rcode] = r
    db.flush()

    pwd = hash_password("password123")
    users_spec = [
        ("ADM-001", "System Administrator", "admin@mining.co.id", "0811-1000-001", "Platform Admin", "SITE-KLM", "HRGA", None, "PLATFORM_ADMIN"),
        ("HSE-001", "Ir. Rendra Pratama", "hse.manager@mining.co.id", "0811-2000-001", "HSE Manager / KTT", "SITE-KLM", "HSE", None, "HSE_MANAGER"),
        ("HRG-001", "Ratna Dewi", "hrga.manager@mining.co.id", "0811-2000-002", "HRGA Manager", "SITE-KLM", "HRGA", None, "HRGA_MANAGER"),
        ("HRD-001", "Nadia Kusuma", "hrd@mining.co.id", "0811-2000-003", "HRD Recruiter", "SITE-KLM", "HRGA", "hrga.manager@mining.co.id", "HRD_RECRUITER"),
        ("PRM-001", "Dewi Lestari", "permit.officer@mining.co.id", "0811-3000-001", "Permit & Camp Officer", "SITE-KLM", "HSE", "hse.manager@mining.co.id", "PERMIT_OFFICER"),
        ("SUP-001", "Bambang Sutrisno", "superior.ops@mining.co.id", "0811-3000-002", "Mining Operations Supervisor", "SITE-KLM", "OPS", None, "SUPERIOR"),
        ("EMP-001", "Ahmad Fauzi", "employee1@mining.co.id", "0812-4000-001", "Senior Dump Truck Operator", "SITE-KLM", "OPS", "superior.ops@mining.co.id", "EMPLOYEE"),
        ("EMP-002", "Siti Rahmawati", "operator@mining.co.id", "0812-4000-002", "Crane & Heavy Equipment Operator", "SITE-KLM", "PLANT", "superior.ops@mining.co.id", "EMPLOYEE"),
        # e-learning demo accounts (roles and course access are managed in the e-learning database)
        ("ELN-001", "E-Learning Admin", "elearning.admin@mining.co.id", "0813-5000-001", "E-Learning Administrator", "SITE-KLM", "HRGA", None, "HRGA_MANAGER"),
        ("ELN-002", "Training Admin Mekanik", "mekanik.admin@mining.co.id", "0813-5000-002", "Training Admin Mekanik", "SITE-KLM", "PLANT", None, "EMPLOYEE"),
        ("ELN-003", "Training Admin HSE", "hse.admin@mining.co.id", "0813-5000-003", "Training Admin HSE", "SITE-KLM", "HSE", None, "EMPLOYEE"),
        ("ELN-004", "Mechanic Learner", "mechanic@mining.co.id", "0813-5000-004", "Mechanic", "SITE-KLM", "PLANT", None, "EMPLOYEE"),
        ("ELN-005", "Operator Learner", "employee@mining.co.id", "0813-5000-005", "Operator", "SITE-KLM", "OPS", None, "EMPLOYEE"),
        ("ELN-006", "Mechanic Assessor", "assessor@mining.co.id", "0813-5000-006", "Mechanic Assessor", "SITE-KLM", "PLANT", None, "EMPLOYEE"),
    ]
    user_map = {}
    for ecode, name, email, phone, pos, scode, dcode, sup_email, rcode in users_spec:
        u = db.query(User).filter(User.email == email).first()
        if not u:
            u = User(
                employee_code=ecode,
                full_name=name,
                email=email,
                phone=phone,
                position_title=pos,
                password_hash=pwd,
                site_id=sites_map[scode].id,
                department_id=depts_map[dcode].id,
                supervisor_id=user_map[sup_email].id if sup_email and sup_email in user_map else None,
                is_active=True,
            )
            db.add(u)
            db.flush()
        if not db.query(UserRole).filter(UserRole.user_id == u.id, UserRole.role_id == role_map[rcode].id).first():
            db.add(UserRole(user_id=u.id, role_id=role_map[rcode].id))
        user_map[email] = u

    db.commit()


if __name__ == "__main__":
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_identity(db)
    print("Centralized Identity Provider DB (mining_identity_db) initialized & seeded.")

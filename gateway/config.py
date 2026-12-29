from functools import lru_cache
from typing import Dict, List

from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSpec(BaseModel):
    slug: str
    brand: str
    name: str
    category: str
    description: str
    project_dir: str
    backend_port: int
    frontend_port: int
    backend_url: str
    frontend_url: str
    gateway_api_base: str
    database: str
    demo_email: str
    health_path: str = "/health"


class GatewaySettings(BaseSettings):
    gateway_name: str = "Mining Operations Platform API Gateway (BFF / OIDC)"
    gateway_port: int = 8000
    public_base_url: str = ""  # e.g. https://miningops.duckdns.org in OCI production
    identity_url: str = "http://127.0.0.1:8008"
    identity_issuer: str = "http://127.0.0.1:8008"
    identity_audience: str = "mining-operations-platform"
    cookie_secure: bool = False
    cookie_samesite: str = "lax"
    cookie_domain: str = ""
    cors_origins: str = (
        "http://localhost:5170,http://127.0.0.1:5170,"
        "http://localhost:5173,http://localhost:5174,http://localhost:5175,"
        "http://localhost:5176,http://localhost:5177,http://localhost:5178,http://localhost:5179,http://localhost:5180,"
        "http://127.0.0.1:5173,http://127.0.0.1:5174,http://127.0.0.1:5175,"
        "http://127.0.0.1:5176,http://127.0.0.1:5177,http://127.0.0.1:5178,http://127.0.0.1:5179,http://127.0.0.1:5180"
    )
    svc_oil_url: str = "http://127.0.0.1:8001"
    svc_leave_url: str = "http://127.0.0.1:8002"
    svc_hazard_url: str = "http://127.0.0.1:8003"
    svc_camp_url: str = "http://127.0.0.1:8004"
    svc_recruitment_url: str = "http://127.0.0.1:8005"
    svc_ftw_url: str = "http://127.0.0.1:8006"
    svc_permit_url: str = "http://127.0.0.1:8007"
    svc_fuel_url: str = "http://127.0.0.1:8009"
    svc_cmms_url: str = "http://127.0.0.1:8010"
    svc_elearning_url: str = "http://127.0.0.1:8011"
    redis_url: str = "redis://127.0.0.1:6379/0"
    event_history_key: str = "mining:events:history"
    proxy_timeout_seconds: float = 60.0

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    def get_services(self) -> List[ServiceSpec]:
        pub = self.public_base_url.rstrip("/")
        gw_origin = pub if pub else f"http://localhost:{self.gateway_port}"

        def _fe_url(slug: str, _dev_port: int) -> str:
            return f"{pub}/{slug}" if pub else f"http://localhost:5170/{slug}"

        return [
            ServiceSpec(
                slug="oil",
                brand="OilFlow",
                name="Oil & Grease Usage Management",
                category="Plant & Maintenance",
                description="Heavy equipment lubricant & grease consumption logs, stock transfers, and shift analytics.",
                project_dir="oil-grease-app",
                backend_port=8001,
                frontend_port=5173,
                backend_url=self.svc_oil_url.rstrip("/"),
                frontend_url=_fe_url("oil", 5173),
                gateway_api_base=f"{gw_origin}/svc/oil/api/v1",
                database="oil_grease_app",
                demo_email="admin@mining.co.id",
            ),
            ServiceSpec(
                slug="leave",
                brand="RosterFlow",
                name="Roster & Leave Flight Management",
                category="HRGA & Travel",
                description="Site roster leave applications, multi-tier approval workflow, and flight ticket coordination.",
                project_dir="leave-app",
                backend_port=8002,
                frontend_port=5174,
                backend_url=self.svc_leave_url.rstrip("/"),
                frontend_url=_fe_url("leave", 5174),
                gateway_api_base=f"{gw_origin}/svc/leave/api/v1",
                database="leave_app",
                demo_email="admin@mining.co.id",
            ),
            ServiceSpec(
                slug="hazard",
                brand="HazardFlow",
                name="HSE Hazard & Unsafe Condition Report",
                category="HSE Safety",
                description="Photo-attached unsafe condition reports, Area PIC action resolution, and HSE/HRGA oversight.",
                project_dir="hazard-report-app",
                backend_port=8003,
                frontend_port=5175,
                backend_url=self.svc_hazard_url.rstrip("/"),
                frontend_url=_fe_url("hazard", 5175),
                gateway_api_base=f"{gw_origin}/svc/hazard/api/v1",
                database="hazard_report_app",
                demo_email="hse.manager@mining.co.id",
            ),
            ServiceSpec(
                slug="camp",
                brand="CampFlow",
                name="Camp Mess, Catering & Light Vehicle",
                category="Site Services & GA",
                description="Mess room & bed booking, Shift 1/2 meal box catering prep sheet, and LV fleet dispatch.",
                project_dir="camp-catering-app",
                backend_port=8004,
                frontend_port=5176,
                backend_url=self.svc_camp_url.rstrip("/"),
                frontend_url=_fe_url("camp", 5176),
                gateway_api_base=f"{gw_origin}/svc/camp/api/v1",
                database="camp_catering_app",
                demo_email="camp.admin@mining.co.id",
            ),
            ServiceSpec(
                slug="recruitment",
                brand="TalentFlow",
                name="Recruitment, Bilingual CV OCR & Offers",
                category="HRD & Talent",
                description="Manpower Requests, bulk multi-CV EN/ID OCR match scoring, hiring pipeline, and offering letters.",
                project_dir="recruitment-app",
                backend_port=8005,
                frontend_port=5177,
                backend_url=self.svc_recruitment_url.rstrip("/"),
                frontend_url=_fe_url("recruitment", 5177),
                gateway_api_base=f"{gw_origin}/svc/recruitment/api/v1",
                database="recruitment_app",
                demo_email="hrd@mining.co.id",
            ),
            ServiceSpec(
                slug="ftw",
                brand="SafeFit",
                name="Daily Fit-To-Work & Fatigue Screening",
                category="HSE Health",
                description="Randomized daily bilingual EN/ID health & fatigue checks, active/inactive Q&A bank, and superior follow-up.",
                project_dir="fit-to-work-app",
                backend_port=8006,
                frontend_port=5178,
                backend_url=self.svc_ftw_url.rstrip("/"),
                frontend_url=_fe_url("ftw", 5178),
                gateway_api_base=f"{gw_origin}/svc/ftw/api/v1",
                database="fit_to_work_app",
                demo_email="hse.manager@mining.co.id",
            ),
            ServiceSpec(
                slug="permit",
                brand="MinePass",
                name="Mine Permit, SIMPER & KIMPER Cards",
                category="HSE Compliance",
                description="Employee passport photo ID cards, customizable CR80 Front/Back templates, QR code, and print PDF.",
                project_dir="permit-card-app",
                backend_port=8007,
                frontend_port=5179,
                backend_url=self.svc_permit_url.rstrip("/"),
                frontend_url=_fe_url("permit", 5179),
                gateway_api_base=f"{gw_origin}/svc/permit/api/v1",
                database="permit_card_app",
                demo_email="permit.officer@mining.co.id",
            ),
            ServiceSpec(
                slug="fuel",
                brand="FuelFlow",
                name="FIMCS Fuel Management & AI Meter OCR",
                category="Fuel & Supply Ops",
                description="FIMCS KPI Summary, OFI/GRV/TFI/TFO fuel transactions, YOLOv8+CRNN Flowmeter & HM OCR, and multi-station reports.",
                project_dir="fuel-management-app",
                backend_port=8009,
                frontend_port=5180,
                backend_url=self.svc_fuel_url.rstrip("/"),
                frontend_url=_fe_url("fuel", 5180),
                gateway_api_base=f"{gw_origin}/svc/fuel/api/v1",
                database="fuel_management_app",
                demo_email="admin@mining.co.id",
            ),
            ServiceSpec(
                slug="cmms",
                brand="PlantFlow",
                name="Plant Maintenance (CMMS) & Daily P2H",
                category="Plant & Maintenance",
                description="Daily P2H pre-start equipment inspections, breakdown Work Orders, Preventive Maintenance (250-2000 HM) schedules, and backlogs.",
                project_dir="plant-maintenance-app",
                backend_port=8010,
                frontend_port=5181,
                backend_url=self.svc_cmms_url.rstrip("/"),
                frontend_url=_fe_url("cmms", 5181),
                gateway_api_base=f"{gw_origin}/svc/cmms/api/v1",
                database="plant_maintenance_app",
                demo_email="admin@mining.co.id",
            ),
            ServiceSpec(
                slug="elearning",
                brand="eLearnFlow",
                name="Department Learning & Assessment (e-Learning)",
                category="HRGA & Training",
                description="Department courses with text, image, video and PDF materials, pre-test, post-test, configurable assessments and grading.",
                project_dir="elearning-app",
                backend_port=8011,
                frontend_port=5182,
                backend_url=self.svc_elearning_url.rstrip("/"),
                frontend_url=_fe_url("elearning", 5182),
                gateway_api_base=f"{gw_origin}/svc/elearning/api/v1",
                database="elearning_app",
                demo_email="mechanic@mining.co.id",
            ),
        ]

    def service_map(self) -> Dict[str, ServiceSpec]:
        return {s.slug: s for s in self.get_services()}


@lru_cache
def get_settings() -> GatewaySettings:
    return GatewaySettings()

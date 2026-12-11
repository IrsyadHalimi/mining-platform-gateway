import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(r"D:\newprojects")
GW_ROOT = ROOT / "mining-platform-gateway"
LOG_DIR = GW_ROOT / "logs"
PID_FILE = LOG_DIR / "pids.json"

REGISTRY = [
    {"slug": "oil", "dir": "oil-grease-app", "be_port": 8001, "fe_port": 5173},
    {"slug": "leave", "dir": "leave-app", "be_port": 8002, "fe_port": 5174},
    {"slug": "hazard", "dir": "hazard-report-app", "be_port": 8003, "fe_port": 5175},
    {"slug": "camp", "dir": "camp-catering-app", "be_port": 8004, "fe_port": 5176},
    {"slug": "recruitment", "dir": "recruitment-app", "be_port": 8005, "fe_port": 5177},
    {"slug": "ftw", "dir": "fit-to-work-app", "be_port": 8006, "fe_port": 5178},
    {"slug": "permit", "dir": "permit-card-app", "be_port": 8007, "fe_port": 5179},
    {"slug": "fuel", "dir": "fuel-management-app", "be_port": 8009, "fe_port": 5180},
]


def _spawn(name: str, cmd: list[str], cwd: Path) -> dict:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    out_f = open(LOG_DIR / f"{name}.out.log", "w", encoding="utf-8")
    err_f = open(LOG_DIR / f"{name}.err.log", "w", encoding="utf-8")
    flags = subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_NO_WINDOW", 0)
    proc = subprocess.Popen(cmd, cwd=str(cwd), stdout=out_f, stderr=err_f, creationflags=flags)
    print(f"  [STARTED] {name} (PID: {proc.pid})")
    return {"name": name, "pid": proc.pid, "cwd": str(cwd)}


def cmd_start(args):
    selected = (
        {s.strip().lower() for s in args.services.split(",") if s.strip()}
        if args.services
        else {r["slug"] for r in REGISTRY}
    )
    pids = []

    print("=== Starting Mining Operations Platform (Redis Pub/Sub + OIDC RS256 + BFF Gateway) ===")

    # 0. Start Redis Pub/Sub Broker on 127.0.0.1:6379 if no Redis server is already running
    import socket
    import time

    def _port_open(port: int) -> bool:
        s = socket.socket()
        s.settimeout(0.4)
        try:
            s.connect(("127.0.0.1", port))
            return True
        except Exception:
            return False
        finally:
            s.close()

    if _port_open(6379):
        print("  [REUSED]  redis-6379 (external Redis server already listening on 127.0.0.1:6379)")
    else:
        gw_python = GW_ROOT / "gateway" / ".venv" / "Scripts" / "python.exe"
        pids.append(
            _spawn(
                "redis-6379",
                [str(gw_python), "-m", "gateway.redis_dev_broker"],
                GW_ROOT,
            )
        )
        time.sleep(0.5)

    # 1. Start Centralized OIDC Identity Provider (Port 8008)
    idp_dir = GW_ROOT / "identity"
    idp_uvicorn = idp_dir / ".venv" / "Scripts" / "uvicorn.exe"
    if idp_uvicorn.exists():
        pids.append(
            _spawn(
                "identity-8008",
                [str(idp_uvicorn), "app.main:app", "--host", "127.0.0.1", "--port", "8008"],
                idp_dir,
            )
        )

    # 2. Start BFF API Gateway (Port 8000)
    gw_uvicorn = GW_ROOT / "gateway" / ".venv" / "Scripts" / "uvicorn.exe"
    pids.append(
        _spawn(
            "gateway-8000",
            [str(gw_uvicorn), "gateway.main:app", "--host", "127.0.0.1", "--port", "8000"],
            GW_ROOT,
        )
    )

    # 3. Start Selected Domain Microservice Backends (8001-8007)
    for svc in REGISTRY:
        if svc["slug"] not in selected:
            continue
        be_dir = ROOT / svc["dir"] / "backend"
        uvicorn = be_dir / ".venv" / "Scripts" / "uvicorn.exe"
        if not uvicorn.exists():
            print(f"  [SKIP] {svc['slug']} backend venv missing: {uvicorn}")
            continue
        pids.append(
            _spawn(
                f"be-{svc['slug']}-{svc['be_port']}",
                [str(uvicorn), "app.main:app", "--host", "127.0.0.1", "--port", str(svc["be_port"])],
                be_dir,
            )
        )

    # 4. Start Unified SSO Portal (5170) & App Frontends (5173-5179)
    if not args.backends_only:
        if not args.no_portal:
            portal_dir = GW_ROOT / "portal"
            if (portal_dir / "node_modules").exists():
                pids.append(_spawn("portal-5170", ["cmd.exe", "/c", "npm.cmd", "run", "dev"], portal_dir))
        for svc in REGISTRY:
            if svc["slug"] not in selected:
                continue
            fe_dir = ROOT / svc["dir"] / "frontend"
            if (fe_dir / "node_modules").exists():
                pids.append(
                    _spawn(f"fe-{svc['slug']}-{svc['fe_port']}", ["cmd.exe", "/c", "npm.cmd", "run", "dev"], fe_dir)
                )

    PID_FILE.write_text(json.dumps(pids, indent=2), encoding="utf-8")
    print("\nStarted! Identity (RS256): :8008 | BFF Gateway: :8000 | SSO Portal: http://localhost:5170")


def cmd_stop(_args):
    if not PID_FILE.exists():
        print("No running platform processes recorded.")
        return
    entries = json.loads(PID_FILE.read_text(encoding="utf-8"))
    for e in entries:
        subprocess.run(
            ["taskkill.exe", "/PID", str(e["pid"]), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(f"  [STOPPED] {e['name']} (PID: {e['pid']})")
    PID_FILE.unlink(missing_ok=True)
    print("All managed platform processes stopped.")


def cmd_status(_args):
    import urllib.request

    try:
        with urllib.request.urlopen("http://127.0.0.1:8000/gateway/health", timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        idp = data.get("identity_provider") or {}
        rdb = data.get("redis_event_bus") or {}
        print(
            f"Gateway: {data['gateway']} | Identity (:8008): {idp.get('status')} ({idp.get('latency_ms')}ms) | "
            f"Redis Pub/Sub (:6379): {rdb.get('status')} ({rdb.get('events_logged', 0)} events) | "
            f"Apps Online: {data['up_count']}/{data['total_services']}"
        )
        print(f"{'SLUG':<12} {'BRAND':<12} {'BE':<6} {'FE':<6} {'STATUS':<8} {'LATENCY'}")
        print("-" * 58)
        for s in data["services"]:
            print(
                f"{s['slug']:<12} {s['brand']:<12} {s['backend_port']:<6} {s['frontend_port']:<6} "
                f"{s['status']:<8} {s['latency_ms']}ms"
            )
    except Exception as exc:
        print(f"API Gateway on http://127.0.0.1:8000 is NOT reachable ({exc}).")
        sys.exit(1)


def main():
    parser = argparse.ArgumentParser(description="Mining Operations Platform Launcher (OIDC SSO + BFF Gateway)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_start = sub.add_parser("start", help="Start Identity Provider, BFF Gateway, Portal & Microservices")
    p_start.add_argument("--services", default="", help="Comma-separated slugs, e.g. ftw,permit")
    p_start.add_argument("--backends-only", action="store_true", help="Start Identity + Gateway + backends only")
    p_start.add_argument("--no-portal", action="store_true", help="Skip Portal UI")
    p_start.set_defaults(func=cmd_start)

    p_stop = sub.add_parser("stop", help="Stop all managed processes")
    p_stop.set_defaults(func=cmd_stop)

    p_status = sub.add_parser("status", help="Show live Gateway & Identity health table")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

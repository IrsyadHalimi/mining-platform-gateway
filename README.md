# Mining Operations Platform — API Gateway, Unified Portal & Nginx Config

Unified Microservices entry layer for all 8 operational applications:
1. **OilFlow (`oil-grease-app`)** — Backend `:8001` | Frontend `:5173` | `/svc/oil/api/v1`
2. **RosterFlow (`leave-app`)** — Backend `:8002` | Frontend `:5174` | `/svc/leave/api/v1`
3. **HazardFlow (`hazard-report-app`)** — Backend `:8003` | Frontend `:5175` | `/svc/hazard/api/v1`
4. **CampFlow (`camp-catering-app`)** — Backend `:8004` | Frontend `:5176` | `/svc/camp/api/v1`
5. **TalentFlow (`recruitment-app`)** — Backend `:8005` | Frontend `:5177` | `/svc/recruitment/api/v1`
6. **SafeFit (`fit-to-work-app`)** — Backend `:8006` | Frontend `:5178` | `/svc/ftw/api/v1`
7. **MinePass (`permit-card-app`)** — Backend `:8007` | Frontend `:5179` | `/svc/permit/api/v1`
8. **FuelFlow (`fuel-management-app`)** — Backend `:8009` | Frontend `:5180` | `/svc/fuel/api/v1`

---

## Why This Works Without Local Nginx (And Still Supports Production Nginx!)
- **Local Development (Windows, zero Nginx / zero Docker needed):**
  Runs our lightweight **Python FastAPI API Gateway** (`gateway/main.py` on port `8000`). It proxies `/svc/<slug>/...` (JSON APIs, multipart photo/CV uploads, CSV exports, HTML print sheets, and `/uploads/...` media files) to `127.0.0.1:8001..8007`, injects `X-Request-ID`, and exposes `/gateway/health` for the **Unified Portal** (`http://localhost:5170`).
- **Production Deployment (Linux VPS / Docker with Nginx):**
  Deploy `nginx/nginx.conf` — it implements the **exact same `/svc/<slug>/` routes**. Zero code changes are needed across any of the 7 frontends or backends!

---

## Quick Commands (Windows — Zero ExecutionPolicy Friction)

### Start Everything (Gateway + Portal + All 7 Apps)
```powershell
cd D:\newprojects\mining-platform-gateway
.\start-all.cmd
```
Then open the **Unified Portal**: http://localhost:5170

### Start Only Specific Modules (Lighter RAM Usage)
```powershell
cd D:\newprojects\mining-platform-gateway
.\start-all.cmd --services ftw,permit
```

### Start Backends + Gateway Only
```powershell
.\start-all.cmd --backends-only
```

### Check Live Health Status
```powershell
.\status.cmd
```

### Stop All Running Services
```powershell
.\stop-all.cmd
```

### Run Gateway Tests
```powershell
cd D:\newprojects\mining-platform-gateway
.\gateway\.venv\Scripts\python.exe -m pytest -v
```

<#
.SYNOPSIS
  Starts the local Python API Gateway (Port 8000), Unified Portal (Port 5170),
  and all 7 Mining Operations Microservices on their dedicated ports (8001-8007 / 5173-5179).
.EXAMPLE
  .\scripts\start-all.ps1                       # Start Gateway + Portal + All 7 apps
  .\scripts\start-all.ps1 -BackendsOnly         # Start Gateway + All 7 backends (no Vite servers)
  .\scripts\start-all.ps1 -Services ftw,permit  # Start Gateway + Portal + only Fit-To-Work & Permit Card
#>
param(
    [string[]]$Services = @("oil", "leave", "hazard", "camp", "recruitment", "ftw", "permit"),
    [switch]$BackendsOnly,
    [switch]$NoPortal
)

$ErrorActionPreference = "Stop"
$Root = "D:\newprojects"
$GwRoot = "$Root\mining-platform-gateway"
$LogDir = "$GwRoot\logs"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# Allow comma-separated string like -Services "ftw,permit"
$Selected = @()
foreach ($item in $Services) {
    $Selected += ($item -split ",") | ForEach-Object { $_.Trim().ToLower() } | Where-Object { $_ }
}

$Registry = @(
    @{ Slug = "oil";         Dir = "oil-grease-app";    BePort = 8001; FePort = 5173 },
    @{ Slug = "leave";       Dir = "leave-app";         BePort = 8002; FePort = 5174 },
    @{ Slug = "hazard";      Dir = "hazard-report-app"; BePort = 8003; FePort = 5175 },
    @{ Slug = "camp";        Dir = "camp-catering-app"; BePort = 8004; FePort = 5176 },
    @{ Slug = "recruitment"; Dir = "recruitment-app";   BePort = 8005; FePort = 5177 },
    @{ Slug = "ftw";         Dir = "fit-to-work-app";   BePort = 8006; FePort = 5178 },
    @{ Slug = "permit";      Dir = "permit-card-app";   BePort = 8007; FePort = 5179 }
)

$Pids = @()

function Start-ManagedProcess {
    param([string]$Name, [string]$WorkDir, [string]$Exe, [string[]]$Args)
    $outLog = "$LogDir\$Name.out.log"
    $errLog = "$LogDir\$Name.err.log"
    $p = Start-Process -FilePath $Exe -ArgumentList $Args -WorkingDirectory $WorkDir `
        -WindowStyle Hidden -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru
    Write-Host "  [STARTED] $Name (PID: $($p.Id))" -ForegroundColor Green
    return @{ Name = $Name; Pid = $p.Id; WorkDir = $WorkDir }
}

Write-Host "=== Starting Mining Operations Platform (Local Python Gateway Mode) ===" -ForegroundColor Cyan

# 1. Start API Gateway (Port 8000)
$gwUvicorn = "$GwRoot\gateway\.venv\Scripts\uvicorn.exe"
$Pids += Start-ManagedProcess -Name "gateway-8000" -WorkDir $GwRoot `
    -Exe $gwUvicorn -Args @("gateway.main:app", "--host", "127.0.0.1", "--port", "8000")

# 2. Start Selected Microservice Backends (8001-8007)
foreach ($svc in $Registry) {
    if ($Selected -notcontains $svc.Slug) { continue }
    $beDir = "$Root\$($svc.Dir)\backend"
    $uvicorn = "$beDir\.venv\Scripts\uvicorn.exe"
    if (-not (Test-Path $uvicorn)) {
        Write-Host "  [SKIP] $($svc.Slug) backend venv not found at $uvicorn" -ForegroundColor Yellow
        continue
    }
    $Pids += Start-ManagedProcess -Name "be-$($svc.Slug)-$($svc.BePort)" -WorkDir $beDir `
        -Exe $uvicorn -Args @("app.main:app", "--host", "127.0.0.1", "--port", "$($svc.BePort)")
}

# 3. Start Unified Portal (Port 5170) & Frontends (5173-5179)
if (-not $BackendsOnly) {
    if (-not $NoPortal) {
        $portalDir = "$GwRoot\portal"
        if (Test-Path "$portalDir\node_modules") {
            $Pids += Start-ManagedProcess -Name "portal-5170" -WorkDir $portalDir `
                -Exe "cmd.exe" -Args @("/c", "npm.cmd run dev")
        }
    }
    foreach ($svc in $Registry) {
        if ($Selected -notcontains $svc.Slug) { continue }
        $feDir = "$Root\$($svc.Dir)\frontend"
        if (Test-Path "$feDir\node_modules") {
            $Pids += Start-ManagedProcess -Name "fe-$($svc.Slug)-$($svc.FePort)" -WorkDir $feDir `
                -Exe "cmd.exe" -Args @("/c", "npm.cmd run dev")
        }
    }
}

$Pids | ConvertTo-Json -Depth 3 | Set-Content "$LogDir\pids.json" -Encoding UTF8

Write-Host ""
Write-Host "All requested services launched! Logs saved to $LogDir" -ForegroundColor Cyan
Write-Host "  - API Gateway   : http://localhost:8000/gateway/health"
if (-not $BackendsOnly -and -not $NoPortal) {
    Write-Host "  - Unified Portal: http://localhost:5170"
}
Write-Host "Run .\scripts\status.ps1 to check live health, or .\scripts\stop-all.ps1 to stop all."

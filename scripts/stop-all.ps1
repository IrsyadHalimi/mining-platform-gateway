$LogDir = "D:\newprojects\mining-platform-gateway\logs"
$PidFile = "$LogDir\pids.json"

if (-not (Test-Path $PidFile)) {
    Write-Host "No running pids.json found at $PidFile." -ForegroundColor Yellow
    exit 0
}

$entries = Get-Content $PidFile -Raw | ConvertFrom-Json
foreach ($e in $entries) {
    try {
        # Kill entire process tree (handles cmd.exe -> node.exe for Vite)
        & taskkill.exe /PID $e.Pid /T /F 2>$null | Out-Null
        Write-Host "  [STOPPED] $($e.Name) (PID: $($e.Pid))" -ForegroundColor Yellow
    } catch {
        Write-Host "  [GONE]    $($e.Name) (PID: $($e.Pid))" -ForegroundColor DarkGray
    }
}

Remove-Item $PidFile -Force -ErrorAction SilentlyContinue
Write-Host "All managed platform processes stopped." -ForegroundColor Cyan

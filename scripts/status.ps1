try {
    $res = Invoke-RestMethod -Uri "http://127.0.0.1:8000/gateway/health" -TimeoutSec 5
    Write-Host "Gateway: $($res.gateway) | Online: $($res.up_count)/$($res.total_services)" -ForegroundColor Cyan
    $res.services | Select-Object slug, brand, backend_port, frontend_port, status, latency_ms | Format-Table -AutoSize
} catch {
    Write-Host "API Gateway on http://127.0.0.1:8000 is NOT running." -ForegroundColor Red
}

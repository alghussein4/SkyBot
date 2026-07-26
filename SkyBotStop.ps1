# Stops the SkyBot server (any process running "uvicorn app.server:app").
$procs = Get-CimInstance Win32_Process -Filter "Name LIKE 'python%.exe'" |
    Where-Object { $_.CommandLine -like "*uvicorn app.server:app*" }
if ($procs) {
    foreach ($p in $procs) {
        Write-Host "Stopping SkyBot server (PID $($p.ProcessId))..."
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
} else {
    Write-Host "SkyBot server is not running."
}
Write-Host "Done."

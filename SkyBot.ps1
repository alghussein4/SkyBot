# SkyBot one-click launcher.
# Starts the server hidden if it isn't running, then opens SkyBot
# in a standalone app window (Edge/Chrome --app mode; falls back to default browser).
$ErrorActionPreference = "SilentlyContinue"
# Works from wherever the project is cloned — no hard-coded paths.
$root = if ($PSScriptRoot) { $PSScriptRoot } else { Split-Path -Parent $MyInvocation.MyCommand.Path }
$log  = Join-Path $root "launcher.log"
"[$(Get-Date -Format 'HH:mm:ss')] launcher started (PS $($PSVersionTable.PSVersion))" | Out-File $log -Encoding utf8
function Log($m) { "[$(Get-Date -Format 'HH:mm:ss')] $m" | Out-File $log -Append -Encoding utf8 }
$py   = Join-Path $root "SkyBotVenv\Scripts\python.exe"
$url  = "http://127.0.0.1:8977"

function Test-SkyBot {
    # Raw TCP probe — immune to system-proxy quirks that break Invoke-WebRequest.
    try {
        $c = New-Object System.Net.Sockets.TcpClient
        $ok = $c.ConnectAsync("127.0.0.1", 8977).Wait(1500)
        $c.Close()
        return $ok
    } catch { return $false }
}

if (-not (Test-SkyBot)) {
    Log "server not responding - cleaning up stale processes"
    # Clean up wedged/orphaned SkyBot servers (e.g. after a crash) so the port is free.
    Get-CimInstance Win32_Process -Filter "Name LIKE 'python%.exe'" |
        Where-Object { $_.CommandLine -like "*uvicorn app.server:app*" } |
        ForEach-Object { Log "killing stale PID $($_.ProcessId)"; Stop-Process -Id $_.ProcessId -Force }
    Start-Sleep -Milliseconds 500

    # First run ever: build the index before serving.
    if (-not (Test-Path (Join-Path $root "data\index\chunks.jsonl"))) {
        Log "no index - running ingestion"
        Start-Process -FilePath $py -ArgumentList "-m", "app.ingest" `
            -WorkingDirectory $root -WindowStyle Hidden -Wait
    }
    Log "starting server: $py"
    $proc = Start-Process -FilePath $py `
        -ArgumentList "-m", "uvicorn", "app.server:app", "--host", "127.0.0.1", "--port", "8977" `
        -WorkingDirectory $root -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $root "server.out.log") `
        -RedirectStandardError  (Join-Path $root "server.err.log")
    Log "spawned PID $($proc.Id)"
    # Wait for the server to come up (max ~30 s).
    for ($i = 0; $i -lt 60; $i++) {
        if (Test-SkyBot) { Log "server is up (after $($i * 0.5)s)"; break }
        Start-Sleep -Milliseconds 500
    }
} else {
    Log "server already running"
}

# Open as an app window (no browser chrome). Edge ships with Windows 11.
$edge   = "${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe"
$edge64 = "${env:ProgramFiles}\Microsoft\Edge\Application\msedge.exe"
$chrome = "${env:ProgramFiles}\Google\Chrome\Application\chrome.exe"
if     (Test-Path $edge)   { Log "opening Edge app window"; Start-Process $edge   "--app=$url" }
elseif (Test-Path $edge64) { Log "opening Edge64 app window"; Start-Process $edge64 "--app=$url" }
elseif (Test-Path $chrome) { Log "opening Chrome app window"; Start-Process $chrome "--app=$url" }
else                       { Log "opening default browser"; Start-Process $url }
Log "launcher done"

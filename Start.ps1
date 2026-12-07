param([switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Net.Http
Set-Location -LiteralPath $PSScriptRoot
$pythonPath = if (Test-Path -LiteralPath '.venv\Scripts\python.exe') { (Resolve-Path -LiteralPath '.venv\Scripts\python.exe').Path } else { (Get-Command python -ErrorAction Stop).Source }
$logDir = Join-Path $PSScriptRoot 'data\logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$healthUrl = 'http://127.0.0.1:8000/api/health'
function Get-StudioHealth {
    try {
        $client = [System.Net.Http.HttpClient]::new([System.Net.Http.HttpClientHandler]@{ UseProxy = $false })
        $client.Timeout = [TimeSpan]::FromSeconds(2)
        $response = $client.GetStringAsync($healthUrl).GetAwaiter().GetResult()
        return ($response | ConvertFrom-Json)
    } catch { return $null } finally { if ($client) { $client.Dispose() } }
}
if (-not (Get-StudioHealth)) {
    $listener = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue
    if ($listener) {
        throw "Port 8000 is held by process $($listener.OwningProcess), but the studio health check failed. Close that stale server before starting again. Logs: data\logs."
    }
    $server = Start-Process -FilePath $pythonPath -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', '8000') -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $logDir 'server.out.log') -RedirectStandardError (Join-Path $logDir 'server.err.log')
    $server.Id | Set-Content -LiteralPath (Join-Path $logDir 'server.pid')
    $ready = $false
    for ($attempt = 0; $attempt -lt 12; $attempt++) {
        if (Get-StudioHealth) { $ready = $true; break }
        $server.Refresh()
        if ($server.HasExited) { break }
        Start-Sleep -Milliseconds 500
    }
    if (-not $ready) {
        Get-Content -LiteralPath (Join-Path $logDir 'server.err.log') -Tail 20
        throw 'The studio did not answer its health check. See data\logs\server.err.log. Check dependencies with python -m pip install -r requirements.txt.'
    }
}
Write-Output 'Studio is responding: http://127.0.0.1:8000/'
if (-not $NoBrowser) { Start-Process 'http://127.0.0.1:8000/' -WindowStyle Hidden }

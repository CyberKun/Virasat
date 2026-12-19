# Run from the repository's Python environment without changing system settings.
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$wheel = Join-Path $PSScriptRoot 'private\runtime\socksio-1.0.0-py3-none-any.whl'
$previous = $env:PYTHONPATH
Push-Location $PSScriptRoot
try {
    if ((Test-Path -LiteralPath $wheel) -and
        (Get-FileHash -LiteralPath $wheel).Hash -eq '95DC1F15F9B34E8D7B16F06D74B8CCF48F609AF32AB33C608D08761C5DCBB1F3') {
        $env:PYTHONPATH = $wheel
    }
    if ($args.Count -eq 0) { & $python server.py } else { & $python @args }
    if ($LASTEXITCODE -ne 0) { throw "Virasat exited with code $LASTEXITCODE" }
} finally {
    $env:PYTHONPATH = $previous
    Pop-Location
}

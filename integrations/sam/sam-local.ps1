# Local-only SAM CLI helper for Virasat. Run from the repository root.
#   .\integrations\sam\sam-local.ps1 check
#   .\integrations\sam\sam-local.ps1 prepare
#   .\integrations\sam\sam-local.ps1 build
#   .\integrations\sam\sam-local.ps1 invoke health
#   .\integrations\sam\sam-local.ps1 start
#   .\integrations\sam\sam-local.ps1 probe      (Sprint 12: ask the running local API for a synthetic plan)
# Local only. SAM skips image refreshes but may build its emulation image.
param(
    [Parameter(Position = 0)][ValidateSet('check', 'prepare', 'build', 'invoke', 'start', 'probe')][string]$Action = 'check',
    [Parameter(Position = 1)][ValidatePattern('^[a-z0-9-]+$')][string]$EventName = 'health',
    [ValidateRange(1024, 65535)][int]$Port = 3001
)
$ErrorActionPreference = 'Stop'
$sam = $PSScriptRoot
$repo = (Resolve-Path (Join-Path $sam '..\..')).Path
$python = Join-Path $repo '.venv\Scripts\python.exe'
$template = Join-Path $sam 'template.yaml'
$buildDir = Join-Path $sam '.aws-sam\build'
$built = Join-Path $buildDir 'template.yaml'
$isolation = Join-Path $sam 'build\aws-isolation'

$credentials = 'AWS_PROFILE', 'AWS_DEFAULT_PROFILE', 'AWS_ACCESS_KEY_ID', 'AWS_SECRET_ACCESS_KEY',
               'AWS_SESSION_TOKEN', 'AWS_SECURITY_TOKEN', 'AWS_WEB_IDENTITY_TOKEN_FILE', 'AWS_ROLE_ARN',
               'AWS_CONTAINER_CREDENTIALS_FULL_URI', 'AWS_CONTAINER_CREDENTIALS_RELATIVE_URI',
               'AWS_CONTAINER_AUTHORIZATION_TOKEN', 'AWS_CONTAINER_AUTHORIZATION_TOKEN_FILE'
$names = 'SAM_CLI_TELEMETRY', 'AWS_EC2_METADATA_DISABLED', 'AWS_DEFAULT_REGION', 'AWS_REGION',
         'AWS_CONFIG_FILE', 'AWS_SHARED_CREDENTIALS_FILE', 'VIRASAT_ALLOW_CLOUD',
         'HF_HUB_OFFLINE', 'OLLAMA_NO_CLOUD'
$names += $credentials
$saved = @{}
foreach ($n in $names) { $saved[$n] = [Environment]::GetEnvironmentVariable($n, 'Process') }

function Find-Tool($name) { $c = Get-Command $name -ErrorAction SilentlyContinue; if ($c) { $c.Source } }

function Report-Prerequisites {
    $samCli = Find-Tool 'sam'
    $runtime = (Find-Tool 'docker'), (Find-Tool 'podman'), (Find-Tool 'finch') | Where-Object { $_ } | Select-Object -First 1
    Write-Output ("SAM CLI:           " + $(if ($samCli) { $samCli } else { 'MISSING (not installed by this script)' }))
    Write-Output ("Container runtime: " + $(if ($runtime) { "$runtime (daemon state not checked)" } else { 'MISSING' }))
    Write-Output  "Lambda image:      cache public.ecr.aws/lambda/python:3.12-x86_64 before offline use."
    Write-Output  "Telemetry:         SAM_CLI_TELEMETRY=0 for SAM commands run by this script."
    return [bool]$samCli
}

try {
    # Offline settings and an empty AWS configuration so no real credentials or profiles are read.
    New-Item -ItemType Directory -Force -Path $isolation | Out-Null
    foreach ($f in 'config', 'credentials') {
        $p = Join-Path $isolation $f
        if (-not (Test-Path -LiteralPath $p)) { New-Item -ItemType File -Path $p | Out-Null }
        if ((Get-Item -LiteralPath $p).Length -ne 0) { throw "Expected empty SAM isolation file at $p" }
    }
    $env:SAM_CLI_TELEMETRY = '0'
    $env:AWS_EC2_METADATA_DISABLED = 'true'
    $env:AWS_DEFAULT_REGION = 'us-east-1'
    $env:AWS_REGION = 'us-east-1'
    $env:AWS_CONFIG_FILE = Join-Path $isolation 'config'
    $env:AWS_SHARED_CREDENTIALS_FILE = Join-Path $isolation 'credentials'
    foreach ($n in $credentials) { Remove-Item -LiteralPath "Env:$n" -ErrorAction SilentlyContinue }
    $env:VIRASAT_ALLOW_CLOUD = '0'
    $env:HF_HUB_OFFLINE = '1'
    $env:OLLAMA_NO_CLOUD = '1'

    if ($Action -eq 'check') { Report-Prerequisites | Where-Object { $_ -isnot [bool] }; return }
    if ($Action -eq 'probe') {
        # Synthetic metadata only, to the fixed loopback planner. Starts nothing.
        & $python -B (Join-Path $sam 's12_jobs.py') --probe --port $Port
        if ($LASTEXITCODE -ne 0) { throw "Planner probe failed" }
        return
    }
    if ($Action -eq 'prepare' -or $Action -eq 'build') {
        & $python -B (Join-Path $sam 'prepare.py')
        if ($LASTEXITCODE -ne 0) { throw "prepare.py failed" }
        if ($Action -eq 'prepare') { return }
    }
    if (-not (Find-Tool 'sam')) {
        Report-Prerequisites | Where-Object { $_ -isnot [bool] }
        throw "SAM CLI is not installed. Install it yourself if you want container checks; this script installs nothing."
    }
    switch ($Action) {
        'build' {
            & sam build --template $template --build-dir $buildDir
        }
        'invoke' {
            $event = Join-Path $sam "events\$EventName.json"
            if (-not (Test-Path -LiteralPath $event)) { throw "Unknown event $EventName" }
            & sam local invoke VirasatLocalFunction --template $built --event $event --skip-pull-image
        }
        'start' {
            Write-Output "Local API at http://127.0.0.1:$Port/api/health (Ctrl+C to stop)."
            & sam local start-api --template $built --host 127.0.0.1 --port $Port --skip-pull-image
        }
    }
    if ($LASTEXITCODE -ne 0) { throw "sam exited with code $LASTEXITCODE" }
} finally {
    foreach ($n in $names) {
        if ($null -eq $saved[$n]) { Remove-Item -LiteralPath "Env:$n" -ErrorAction SilentlyContinue }
        else { [Environment]::SetEnvironmentVariable($n, $saved[$n], 'Process') }
    }
}

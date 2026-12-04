#Requires -RunAsAdministrator
# Lower the measurement noise: lock the CPU at 99% (turns off Turbo Boost on
# Intel), and keep Defender from scanning the repo while runs write their CSVs.
# Saves the previous values to temp\noise\saved-state.json (not in git);
# noise-off.ps1 puts them back. Windows only, run as administrator.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$here = Join-Path $repo 'temp\noise'
New-Item -ItemType Directory -Force $here | Out-Null
$stateFile = Join-Path $here 'saved-state.json'

if (Test-Path $stateFile) {
    throw "saved-state.json already exists: the settings are already changed. Run noise-off.ps1 first."
}

function Get-AcIndex([string]$setting) {
    $line = powercfg /query SCHEME_CURRENT SUB_PROCESSOR $setting | Select-String 'Current AC Power Setting Index'
    if (-not $line) { throw "powercfg could not read $setting" }
    return [Convert]::ToInt32(($line.Line -split ':')[-1].Trim(), 16)
}

function Invoke-Powercfg([string[]]$arguments) {
    powercfg @arguments
    if ($LASTEXITCODE -ne 0) { throw "powercfg $arguments failed ($LASTEXITCODE)" }
}

$scheme = [regex]::Match((powercfg /getactivescheme | Out-String), '[0-9a-fA-F-]{36}').Value
$state = [ordered]@{
    saved_at       = (Get-Date).ToString('s')
    scheme         = $scheme
    proc_max_ac    = Get-AcIndex 'PROCTHROTTLEMAX'
    proc_min_ac    = Get-AcIndex 'PROCTHROTTLEMIN'
    defender_added = $false
    exclusions     = @()
}

# 1. a full copy of the power plan, in case anything goes wrong
$backup = Join-Path $here 'power-plan-backup.pow'
if (Test-Path $backup) { Remove-Item $backup }
Invoke-Powercfg @('/export', $backup, $scheme)

# 2. Defender: exclude the repo, but only if it is not excluded already
try {
    $state.exclusions = @((Get-MpPreference).ExclusionPath | Where-Object { $_ })
    if ($state.exclusions -notcontains $repo) {
        Add-MpPreference -ExclusionPath $repo
        $state.defender_added = $true
    }
} catch {
    Write-Warning "Defender not changed ($($_.Exception.Message)). Measuring still works."
}

# Save BEFORE touching the CPU, so noise-off.ps1 can always restore.
$state | ConvertTo-Json | Set-Content -Path $stateFile -Encoding utf8

# 3. CPU locked at 99% while plugged in (no turbo, no frequency swings)
Invoke-Powercfg @('/setacvalueindex', 'SCHEME_CURRENT', 'SUB_PROCESSOR', 'PROCTHROTTLEMAX', '99')
Invoke-Powercfg @('/setacvalueindex', 'SCHEME_CURRENT', 'SUB_PROCESSOR', 'PROCTHROTTLEMIN', '99')
Invoke-Powercfg @('/setactive', 'SCHEME_CURRENT')

Write-Host "noise-on: CPU max/min $($state.proc_max_ac)%/$($state.proc_min_ac)% -> 99%/99% (AC)." -ForegroundColor Green
Write-Host "          Defender exclusion added: $($state.defender_added). Saved state: $stateFile"
Write-Host "          Keep the charger plugged in. Check Task Manager: CPU speed should stay at or below base speed."

#Requires -RunAsAdministrator
# Put back what noise-on.ps1 changed, from temp\noise\saved-state.json, and check it.
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$here = Join-Path $repo 'temp\noise'
$stateFile = Join-Path $here 'saved-state.json'

if (-not (Test-Path $stateFile)) {
    Write-Host "noise-off: nothing to restore (no saved-state.json)." -ForegroundColor Yellow
    return
}
$state = Get-Content $stateFile -Raw | ConvertFrom-Json

function Get-AcIndex([string]$setting) {
    $line = powercfg /query SCHEME_CURRENT SUB_PROCESSOR $setting | Select-String 'Current AC Power Setting Index'
    return [Convert]::ToInt32(($line.Line -split ':')[-1].Trim(), 16)
}

powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMAX $state.proc_max_ac
powercfg /setacvalueindex SCHEME_CURRENT SUB_PROCESSOR PROCTHROTTLEMIN $state.proc_min_ac
powercfg /setactive SCHEME_CURRENT

if ($state.defender_added) {
    try { Remove-MpPreference -ExclusionPath $repo }
    catch { Write-Warning "Could not remove the Defender exclusion: $($_.Exception.Message)" }
}

# Check before forgetting the saved state
$max = Get-AcIndex 'PROCTHROTTLEMAX'
$min = Get-AcIndex 'PROCTHROTTLEMIN'
$defenderOk = $true
if ($state.defender_added) {
    try { $defenderOk = @((Get-MpPreference).ExclusionPath) -notcontains $repo } catch { $defenderOk = $false }
}
if ($max -eq $state.proc_max_ac -and $min -eq $state.proc_min_ac -and $defenderOk) {
    Move-Item $stateFile (Join-Path $here ("restored-" + (Get-Date -Format 'yyyyMMdd-HHmm') + ".json"))
    Write-Host "noise-off: restored CPU max/min to $max%/$min% (AC); Defender exclusion removed: $($state.defender_added)." -ForegroundColor Green
    Write-Host "           Now resume Windows Update, Wi-Fi, OneDrive and notifications by hand."
} else {
    Write-Warning "Not fully restored: CPU $max%/$min% (want $($state.proc_max_ac)%/$($state.proc_min_ac)%), Defender ok: $defenderOk. saved-state.json kept; run this script again."
}

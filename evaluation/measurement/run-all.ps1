#Requires -RunAsAdministrator
# Re-measure everything and redo the analysis, start to end (about 2 hours):
#   1. checks with normal settings: unit tests, then verification of the simulator
#   2. a copy of evaluation\results goes to temp\old\results-<time> (checked by
#      hash), and the old measurements are moved away so every run is measured again
#   3. noise settings on -> measure phase 1 and phase 2 -> settings back (also on error / Ctrl+C)
#   4. per phase: warm-up check, compute-first check, simulate, validate, analyze
#   5. build report/main.pdf
#   pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1 -DryRun     # only print the plan
#   pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1             # run it
#   pwsh -NoProfile -ExecutionPolicy Bypass -File evaluation\measurement\run-all.ps1 -Shutdown   # overnight: power off at the end
# Interrupted? Run it again. While temp\noise\remeasure-in-progress.json exists
# nothing is copied or moved again, and the measurement skips runs that already
# have a CSV and a JSON.
param([switch]$DryRun, [switch]$Shutdown)
$ErrorActionPreference = 'Stop'
$repo = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Set-Location $repo
$noiseDir = Join-Path $repo 'temp\noise'
New-Item -ItemType Directory -Force $noiseDir | Out-Null
$log = Join-Path $noiseDir ("run-all-" + (Get-Date -Format 'yyyyMMdd-HHmm') + ".log")
$marker = Join-Path $noiseDir 'remeasure-in-progress.json'
$results = Join-Path $repo 'evaluation\results'
$phases = @(1, 2)

function Write-Log([string]$text, [string]$color = 'Gray') {
    $text | Tee-Object -FilePath $log -Append | Write-Host -ForegroundColor $color
}

function Invoke-Step([string]$title, [string[]]$arguments) {
    Write-Log "`n=== $title === $(Get-Date -Format 'HH:mm')" 'Cyan'
    uv run python @arguments 2>&1 | Tee-Object -FilePath $log -Append
    if ($LASTEXITCODE -ne 0) { throw "$title failed (exit $LASTEXITCODE), see $log" }
}

function Get-RelativeHashes([string]$root) {
    $hashes = @{}
    foreach ($file in Get-ChildItem $root -Recurse -File) {
        $hashes[$file.FullName.Substring($root.Length)] = (Get-FileHash $file.FullName -Algorithm SHA1).Hash
    }
    return $hashes
}

# Copy evaluation\results away, check the copy, then move the old measurements
# out so that run_measurements measures every run again.
function Save-OldResults {
    $stamp = Get-Date -Format 'yyyyMMdd-HHmm'
    $backup = Join-Path $repo "temp\old\results-before-remeasure-$stamp"
    New-Item -ItemType Directory -Force (Split-Path $backup) | Out-Null
    Copy-Item $results $backup -Recurse
    $source, $copy = (Get-RelativeHashes $results), (Get-RelativeHashes $backup)
    $bad = @($source.Keys | Where-Object { $copy[$_] -ne $source[$_] })
    if ($bad.Count -gt 0 -or $copy.Count -ne $source.Count) {
        throw "backup check failed ($($bad.Count) files differ, $($copy.Count) of $($source.Count) copied); not measuring"
    }
    Write-Log "old results copied to $backup ($($copy.Count) files, SHA1 checked)"
    foreach ($phase in $phases) {
        $old = Join-Path $results "raw\real\phase$phase"
        if (Test-Path $old) {
            $moved = Join-Path $repo "temp\old\phase$phase-real-moved-$stamp"
            Move-Item $old $moved
            Write-Log "phase ${phase}: old measurements moved to $moved"
        }
    }
    @{ backup = $backup; started = (Get-Date).ToString('s') } | ConvertTo-Json | Set-Content $marker -Encoding utf8
}

if ($DryRun) {
    foreach ($phase in $phases) {
        Invoke-Step "plan phase $phase" @('-m', 'evaluation.experiments.run_measurements', '--phase', "$phase", '--dry-run')
    }
    if (Test-Path $marker) {
        Write-Host "resuming an interrupted re-measurement: $(Get-Content $marker -Raw)"
    } else {
        Write-Host "a fresh re-measurement: evaluation\results will be copied to temp\old\ and the old runs moved away first"
    }
    Write-Host "shutdown at the end: $Shutdown"
    return
}

try {
    # 1. checks first: no point measuring for 2 hours if the code is broken
    Invoke-Step 'unit tests' @('-m', 'unittest', 'discover', '-s', 'tests')
    Invoke-Step 'verify the simulator' @('-m', 'evaluation.experiments.verify_simulator')

    # 2. keep the old data
    if (Test-Path $marker) {
        Write-Log "resuming: $(Get-Content $marker -Raw)"
    } else {
        Save-OldResults
    }

    # 3. measurements, with the noise settings
    & (Join-Path $PSScriptRoot 'noise-on.ps1') *>&1 | Tee-Object -FilePath $log -Append
    try {
        foreach ($phase in $phases) {
            Invoke-Step "measure phase $phase" @('-m', 'evaluation.experiments.run_measurements', '--phase', "$phase")
        }
    } finally {
        & (Join-Path $PSScriptRoot 'noise-off.ps1') *>&1 | Tee-Object -FilePath $log -Append
    }
    Remove-Item $marker

    # 4. analysis does not measure anything, so it runs with the normal settings
    foreach ($phase in $phases) {
        Invoke-Step "phase ${phase}: warm-up check" @('-m', 'evaluation.experiments.check_warmup', '--phase', "$phase")
        Invoke-Step "phase ${phase}: compute first" @('-m', 'evaluation.experiments.check_compute_first', '--phase', "$phase")
        Invoke-Step "phase ${phase}: simulate"      @('-m', 'evaluation.experiments.run_simulations', '--phase', "$phase")
        Invoke-Step "phase ${phase}: validate"      @('-m', 'evaluation.experiments.validate_model', '--phase', "$phase")
        Invoke-Step "phase ${phase}: analyze"       @('-m', 'evaluation.experiments.analyze_results', '--phase', "$phase")
    }

    # 5. the report; a LaTeX problem must not hide that the data is done
    Write-Log "`n=== report === $(Get-Date -Format 'HH:mm')" 'Cyan'
    try {
        make report 2>&1 | Tee-Object -FilePath $log -Append
        if ($LASTEXITCODE -ne 0) { Write-Log "report build failed (exit $LASTEXITCODE); the data is still complete" 'Yellow' }
    } catch {
        Write-Log "report build skipped: $($_.Exception.Message)" 'Yellow'
    }
    Write-Log "`ndone at $(Get-Date -Format 'HH:mm'); log in $log" 'Green'
} catch {
    Write-Log "`nSTOPPED at $(Get-Date -Format 'HH:mm'): $($_.Exception.Message)" 'Red'
} finally {
    if ($Shutdown) {
        Write-Log "power off in 2 minutes (cancel with: shutdown /a)" 'Yellow'
        shutdown.exe /s /t 120 /c "Measurement pipeline finished, see temp\noise\run-all-*.log"
    }
}

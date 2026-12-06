# Capture all CLI arguments via $args
$ScriptArgs = $args

$repo = "c:\Users\barf9\Desktop\FAST MVH-KDT"
$runsDir = Join-Path $repo "benchmarks\runs"
if (-not (Test-Path $runsDir)) {
    New-Item -ItemType Directory -Path $runsDir -Force | Out-Null
}

$stdout = Join-Path $runsDir "detached_stdout.log"
$stderr = Join-Path $runsDir "detached_stderr.log"
$pidFile = Join-Path $runsDir "detached_pid.txt"

Write-Host "==============================================================================="
Write-Host "FAST MVH-KDT: Launching Resilient Benchmark Campaign (Detached)"
Write-Host "==============================================================================="
Write-Host "Working Directory: $repo"
Write-Host "Script:            benchmarks\run_resilient_campaign.py"
Write-Host "Command line args: $($ScriptArgs -join ' ')"
Write-Host "Stdout log:        $stdout"
Write-Host "Stderr log:        $stderr"
Write-Host "==============================================================================="

$python = (Get-Command python.exe).Source
$argList = @("-u", "benchmarks\run_resilient_campaign.py") + $ScriptArgs

$proc = Start-Process -FilePath $python -ArgumentList $argList -WorkingDirectory $repo -RedirectStandardOutput $stdout -RedirectStandardError $stderr -WindowStyle Hidden -PassThru

$proc.Id | Out-File -FilePath $pidFile -Encoding ascii

Write-Host ""
Write-Host "[SUCCESS] Campaign runner detached successfully in background!"
Write-Host "Process ID (PID): $($proc.Id)"
Write-Host ""
Write-Host "The campaign will continue running even if:"
Write-Host "  - You close this terminal window"
Write-Host "  - You disconnect from WiFi / Remote Desktop"
Write-Host "  - The IDE restarts"
Write-Host ""
Write-Host "Monitoring Commands:"
Write-Host "  View live stdout:     Get-Content -Path `"$stdout`" -Wait"
Write-Host "  View live progress:   Get-Content -Path `"$runsDir\live_progress.log`" -Wait"
Write-Host "  View status JSON:     Get-Content -Path `"$runsDir\heartbeat_status.json`""
Write-Host "  Stop process:         Stop-Process -Id $($proc.Id)"
Write-Host "==============================================================================="

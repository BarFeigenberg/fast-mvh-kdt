#!/usr/bin/env python3
"""
FAST-MVH: Detached Background Campaign Launcher
Spawns run_resilient_campaign.py as an independent, detached Windows process
(DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP) that persists across terminal closes,
IDE reloads, and user logouts.
"""

import os
import sys
import subprocess

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUNS_DIR = os.path.join(REPO_DIR, "benchmarks", "runs")
os.makedirs(RUNS_DIR, exist_ok=True)

STDOUT_LOG = os.path.join(RUNS_DIR, "detached_stdout.log")
STDERR_LOG = os.path.join(RUNS_DIR, "detached_stderr.log")
PID_FILE = os.path.join(RUNS_DIR, "detached_pid.txt")

SCRIPT_PATH = os.path.join(REPO_DIR, "benchmarks", "run_resilient_campaign.py")

# Windows process detachment flags
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200
CREATE_NO_WINDOW = 0x08000000

def main():
    cli_args = sys.argv[1:]

    print("=" * 80)
    print("FAST-MVH: Launching Resilient Benchmark Campaign (Detached)")
    print("=" * 80)
    print(f"Working Directory: {REPO_DIR}")
    print(f"Python Executable: {sys.executable}")
    print(f"Script:            {SCRIPT_PATH}")
    print(f"Command line args: {' '.join(cli_args) if cli_args else '(default ablation)'}")
    print(f"Stdout log:        {STDOUT_LOG}")
    print(f"Stderr log:        {STDERR_LOG}")
    print("=" * 80)

    stdout_f = open(STDOUT_LOG, "a", encoding="utf-8")
    stderr_f = open(STDERR_LOG, "a", encoding="utf-8")

    cmd = [sys.executable, "-u", SCRIPT_PATH] + cli_args

    flags = 0
    if os.name == 'nt':
        flags = DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW

    proc = subprocess.Popen(
        cmd,
        stdout=stdout_f,
        stderr=stderr_f,
        cwd=REPO_DIR,
        creationflags=flags
    )

    with open(PID_FILE, "w", encoding="utf-8") as f:
        f.write(str(proc.pid))

    target_out_dir = RUNS_DIR
    for i, a in enumerate(cli_args):
        if a == "--out-dir" and i + 1 < len(cli_args):
            target_out_dir = os.path.abspath(cli_args[i + 1])
        elif a.startswith("--out-dir="):
            target_out_dir = os.path.abspath(a.split("=", 1)[1])

    print(f"\n[SUCCESS] Campaign runner detached successfully in background!")
    print(f"Process ID (PID): {proc.pid}")
    print("\nThe campaign will continue running even if:")
    print("  - You close this terminal window")
    print("  - You disconnect from WiFi / Remote Desktop")
    print("  - The IDE restarts")
    print("\nMonitoring Commands:")
    print(f"  View live stdout:     Get-Content -Path \"{STDOUT_LOG}\" -Wait")
    print(f"  View live progress:   Get-Content -Path \"{os.path.join(target_out_dir, 'live_progress.log')}\" -Wait")
    print(f"  View status JSON:     Get-Content -Path \"{os.path.join(target_out_dir, 'heartbeat_status.json')}\"")
    print(f"  Stop process:         Stop-Process -Id {proc.pid}")
    print("=" * 80)


if __name__ == "__main__":
    main()

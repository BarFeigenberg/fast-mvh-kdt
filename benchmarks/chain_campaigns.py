import sys
import time
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CSV_88 = ROOT / "benchmarks" / "runs" / "families_88_campaign" / "families_88_results.csv"
DEEP_SCRIPT = ROOT / "benchmarks" / "run_deep_timeout_campaign.py"
CREATE_NO_WINDOW = 0x08000000

print("Waiting for 88-instance campaign to reach 880 rows...")
while True:
    if CSV_88.exists():
        with open(CSV_88, "r", encoding="utf-8") as f:
            count = sum(1 for line in f if line.strip()) - 1
            if count >= 880:
                print(f"88-instance campaign complete ({count} rows). Launching Deep Timeout Campaign...")
                break
    time.sleep(10)

proc = subprocess.run([sys.executable, str(DEEP_SCRIPT)], creationflags=CREATE_NO_WINDOW)

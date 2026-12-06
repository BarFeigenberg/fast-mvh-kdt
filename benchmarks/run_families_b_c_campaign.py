import os
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNNER = ROOT / "scratchpad" / "build" / "Release" / "generality_families_runner.exe"
OUT_DIR = ROOT / "benchmarks" / "runs" / "families_b_c_campaign"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "families_b_c_results.csv"

CREATE_NO_WINDOW = 0x08000000

ALGOS = [
    "FAMILY_B_NAMOA_DR",          # Family B: Single-Valued Ideal Heuristic + DR
    "FAMILY_C_NAMOA_FULL_D_MVH",  # Family C (1): Full M-D Dominance without DR + MVH
    "FAMILY_C_NAMOA_DR_MVH_EAGER" # Family C (2): Eager (s, h_i) State-Heuristic Pairs + DR
]

STAGES = [
    "BASELINE",
    "ONLY_LOCAL_KDT",
    "ONLY_GOAL_KDT",
    "BOTH_KDT",
    "FAST_FULL"
]

import sys
sys.path.insert(0, str(ROOT))
from benchmarks.run_felner_sweeps import SUITE_24

def parse_kv(stdout: str):
    res = {}
    for line in stdout.splitlines():
        if "algo=" in line and "mode=" in line:
            for part in line.strip().split("\t"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    res[k] = v
    return res

def main():
    done = set()
    if OUT_CSV.exists():
        with open(OUT_CSV, "r", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                done.add((r["instance_id"], r["algo"], r["mode"]))

    fieldnames = [
        "instance_id", "domain", "M", "algo", "mode",
        "runtime_s", "num_solutions", "num_expansion", "num_generation",
        "num_reinsertion", "cmpchk", "cmpupd", "cmp_chooseh",
        "num_local_trees", "goal_is_tree", "time_limit_reached"
    ]

    write_header = not OUT_CSV.exists() or len(done) == 0
    with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for inst in SUITE_24:
            iid = inst["name"]
            dom = inst["domain"]
            m_val = inst["M"]
            map_dir = str(ROOT / inst["map"])
            s_node = inst["start"]
            g_node = inst["goal"]
            objs = inst.get("objectives", [])
            mvh_file = str(ROOT / inst["base_mvh"]) if inst.get("base_mvh") else str(ROOT / "benchmarks" / "runs" / "felner_phase2_campaign" / "mvhs" / f"{iid}_base_apex.mvh")
            for algo in ALGOS:
                for stage in STAGES:
                    if (iid, algo, stage) in done:
                        continue
                    cmd = [
                        str(RUNNER),
                        "--map", map_dir,
                        "--start", str(s_node),
                        "--goal", str(g_node),
                        "--algo", algo,
                        "--mode", stage,
                        "--cutoffTime", "120"
                    ]
                    if algo != "FAMILY_B_NAMOA_DR" and os.path.exists(mvh_file):
                        cmd += ["--mvh", mvh_file]
                    if objs:
                        cmd += ["--objectives"] + [str(o) for o in objs]
                    proc = subprocess.run(
                        cmd,
                        capture_output=True,
                        text=True,
                        creationflags=CREATE_NO_WINDOW
                    )
                    kv = parse_kv(proc.stdout)
                    if not kv:
                        continue
                    row = {
                        "instance_id": iid,
                        "domain": dom,
                        "M": m_val,
                        "algo": algo,
                        "mode": stage,
                        "runtime_s": kv.get("runtime_s", ""),
                        "num_solutions": kv.get("num_solutions", ""),
                        "num_expansion": kv.get("num_expansion", ""),
                        "num_generation": kv.get("num_generation", ""),
                        "num_reinsertion": kv.get("num_reinsertion", ""),
                        "cmpchk": kv.get("cmpchk", ""),
                        "cmpupd": kv.get("cmpupd", ""),
                        "cmp_chooseh": kv.get("cmp_chooseh", ""),
                        "num_local_trees": kv.get("num_local_trees", ""),
                        "goal_is_tree": kv.get("goal_is_tree", ""),
                        "time_limit_reached": kv.get("time_limit_reached", "")
                    }
                    writer.writerow(row)
                    f.flush()
                    print(f"[{iid}] {algo} | {stage}: {row['runtime_s']}s sols={row['num_solutions']}")

if __name__ == "__main__":
    main()

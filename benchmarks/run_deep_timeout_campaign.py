import os
import sys
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.run_resilient_campaign import build_catalog_88, ensure_mvh

RUNNER = ROOT / "scratchpad" / "build" / "Release" / "generality_families_runner.exe"
OUT_DIR = ROOT / "benchmarks" / "runs" / "deep_timeout_campaign"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "deep_timeout_results.csv"

CREATE_NO_WINDOW = 0x08000000

# 10 Premier Hard / Outlier Instances across all 4 domains
SELECTED_INSTANCES = [
    "grid_8x8_M8_rho0.0",          # Grids M=8 (pinnacle grid benchmark, 369k solutions)
    "grid_8x8_M7_rho0.0",          # Grids M=7 (207k solutions)
    "grid10_M5_rho-0.2",           # Grids M=5 (56k solutions, negatively correlated)
    "bay_8d_800_M8_s100_g800",     # Roadmaps M=8 (357k solutions)
    "bay_8d_800_M8_s500_g800",     # Roadmaps M=8 (302k solutions)
    "bay_8d_800_M7_s100_g800",     # Roadmaps M=7 (231k solutions)
    "bay_8d_800_M6_s800_g1",       # Roadmaps M=6 (94k solutions)
    "panda_RRG8_Q0017_s979_g249",  # Robotics M=8 (31k solutions)
    "panda_RRG8_Q0001_s377_g407",  # Robotics M=8 (26k solutions)
    "panda_RRG8_Q0008_s831_g389",  # Robotics M=8 (29k solutions)
]

ALGOS = [
    "FAMILY_B_NAMOA_DR",          # Family B: Single-Valued Ideal Heuristic + DR
    "FAMILY_C_NAMOA_FULL_D_MVH",  # Family C-1: Full M-D Dominance without DR + MVH
]

# 3 Focused Stages to test separation within the 6-hour time window
STAGES = [
    "BASELINE",
    "BOTH_KDT",
    "FAST_FULL"
]

TIMEOUT_SECONDS = 360  # 6 minutes per run (10 instances * 2 algos * 3 stages = 60 runs max -> ~4-5 hours)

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
    catalog_map = {x["name"]: x for x in build_catalog_88()}
    print(f"Deep Scaling Timeout Campaign: {len(SELECTED_INSTANCES)} instances, {len(ALGOS)} algos, {len(STAGES)} stages (Cutoff = {TIMEOUT_SECONDS}s).")

    done = set()
    if OUT_CSV.exists():
        with open(OUT_CSV, "r", newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                done.add((r["instance_id"], r["algo"], r["mode"]))

    fieldnames = [
        "instance_id", "domain", "suite", "tier", "M", "rho", "algo", "mode",
        "runtime_s", "num_solutions", "num_expansion", "num_generation",
        "num_reinsertion", "cmpchk", "cmpupd", "cmp_chooseh",
        "num_local_trees", "goal_is_tree", "time_limit_reached"
    ]

    write_header = not OUT_CSV.exists() or len(done) == 0
    with open(OUT_CSV, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        if write_header:
            writer.writeheader()

        for iname in SELECTED_INSTANCES:
            inst = catalog_map[iname]
            iid = inst["name"]
            dom = inst["domain"]
            ste = inst.get("suite", "")
            tier = inst.get("tier", "")
            m_val = inst["M"]
            rho = inst.get("rho", 0.0)
            map_dir = inst["map"]
            s_node = inst["start"]
            g_node = inst["goal"]
            objs = inst.get("objectives", [])
            eps = inst.get("eps", 0.0)
            mvh_file = inst.get("mvh", "")

            if not mvh_file:
                try:
                    mvh_dir = os.path.join(map_dir, "mvhs")
                    mvh_file = ensure_mvh(map_dir, g_node, eps, mvh_dir)
                except Exception as e:
                    print(f"[{iid}] Warning: could not ensure MVH: {e}")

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
                        "--cutoffTime", str(TIMEOUT_SECONDS)
                    ]
                    if algo == "FAMILY_C_NAMOA_FULL_D_MVH" and mvh_file and os.path.exists(mvh_file):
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
                        row = {
                            "instance_id": iid,
                            "domain": dom,
                            "suite": ste,
                            "tier": tier,
                            "M": m_val,
                            "rho": rho,
                            "algo": algo,
                            "mode": stage,
                            "runtime_s": str(float(TIMEOUT_SECONDS)),
                            "num_solutions": "0",
                            "num_expansion": "0",
                            "num_generation": "0",
                            "num_reinsertion": "0",
                            "cmpchk": "0",
                            "cmpupd": "0",
                            "cmp_chooseh": "0",
                            "num_local_trees": "0",
                            "goal_is_tree": "0",
                            "time_limit_reached": "1"
                        }
                    else:
                        row = {
                            "instance_id": iid,
                            "domain": dom,
                            "suite": ste,
                            "tier": tier,
                            "M": m_val,
                            "rho": rho,
                            "algo": algo,
                            "mode": stage,
                            "runtime_s": kv.get("runtime_s", str(float(TIMEOUT_SECONDS))),
                            "num_solutions": kv.get("num_solutions", "0"),
                            "num_expansion": kv.get("num_expansion", "0"),
                            "num_generation": kv.get("num_generation", "0"),
                            "num_reinsertion": kv.get("num_reinsertion", "0"),
                            "cmpchk": kv.get("cmpchk", "0"),
                            "cmpupd": kv.get("cmpupd", "0"),
                            "cmp_chooseh": kv.get("cmp_chooseh", "0"),
                            "num_local_trees": kv.get("num_local_trees", "0"),
                            "goal_is_tree": kv.get("goal_is_tree", "0"),
                            "time_limit_reached": kv.get("time_limit_reached", "0")
                        }

                    writer.writerow(row)
                    f.flush()
                    status = "OK" if row["time_limit_reached"] == "0" else "TIMEOUT"
                    print(f"[{iid}] {algo} | {stage}: {row['runtime_s']}s sols={row['num_solutions']} ({status})", flush=True)

if __name__ == "__main__":
    main()

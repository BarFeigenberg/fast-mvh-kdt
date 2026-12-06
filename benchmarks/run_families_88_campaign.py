import os
import sys
import csv
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from benchmarks.run_resilient_campaign import build_catalog_88, ensure_mvh

RUNNER = ROOT / "scratchpad" / "build" / "Release" / "generality_families_runner.exe"
OUT_DIR = ROOT / "benchmarks" / "runs" / "families_88_campaign"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_CSV = OUT_DIR / "families_88_results.csv"

CREATE_NO_WINDOW = 0x08000000

ALGOS = [
    "FAMILY_B_NAMOA_DR",          # Family B: Single-Valued Ideal Heuristic + DR
    "FAMILY_C_NAMOA_FULL_D_MVH",  # Family C-1: Full M-D Dominance without DR + MVH
]

STAGES = [
    "BASELINE",
    "ONLY_LOCAL_KDT",
    "ONLY_GOAL_KDT",
    "BOTH_KDT",
    "FAST_FULL"
]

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
    catalog = build_catalog_88()
    print(f"Loaded {len(catalog)} instances from build_catalog_88().")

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

        for inst in catalog:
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

            if "FAMILY_C_NAMOA_FULL_D_MVH" in ALGOS and not mvh_file:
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
                        "--cutoffTime", "60"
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
                        # Timeout or failed
                        row = {
                            "instance_id": iid,
                            "domain": dom,
                            "suite": ste,
                            "tier": tier,
                            "M": m_val,
                            "rho": rho,
                            "algo": algo,
                            "mode": stage,
                            "runtime_s": "60.0",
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
                            "runtime_s": kv.get("runtime_s", "60.0"),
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

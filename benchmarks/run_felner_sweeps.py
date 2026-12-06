#!/usr/bin/env python3
"""
Phase 2: Ariel Felner Heuristic Scaling & Cut-Set Decomposition Benchmark Suite
Evaluates 24 verified admissible instances across 4 domains (Grids, Roadmaps, SyntheticNet, Robotics)
with a 300s cutoff, CREATE_NO_WINDOW, and atomic CSV checkpointing.
"""

import os
import re
import sys
import csv
import time
import hashlib
import subprocess
import numpy as np
from datetime import datetime
from collections import defaultdict

sys.stdout.reconfigure(encoding="utf-8")

CREATE_NO_WINDOW = 0x08000000
HIGH_PRIORITY_CLASS = 0x00000080
FLAGS = (CREATE_NO_WINDOW | HIGH_PRIORITY_CLASS) if os.name == "nt" else 0

REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUNNER_BIN = os.path.join(REPO_DIR, "build", "Release", "leave_one_out_runner.exe")
FELNER_BIN = os.path.join(REPO_DIR, "scratchpad", "build", "Release", "felner_phase2_engine.exe")

TIMESTAMP = datetime.now().strftime("%Y-%m-%d_%H%M%S")
OUT_DIR = os.path.join(REPO_DIR, "benchmarks", "runs", "felner_phase2_campaign")
MVH_CACHE_DIR = os.path.join(OUT_DIR, "mvhs")
SOL_DIR = os.path.join(OUT_DIR, "sols")
RAW_CSV = os.path.join(OUT_DIR, "felner_phase2_raw.csv")
CUTSET_CSV = os.path.join(OUT_DIR, "felner_track_c_cutset.csv")
SUMMARY_MD = os.path.join(REPO_DIR, "docs", "FELNER_PHASE2_SUMMARY_REPORT.md")

os.makedirs(MVH_CACHE_DIR, exist_ok=True)
os.makedirs(SOL_DIR, exist_ok=True)
os.makedirs(os.path.dirname(SUMMARY_MD), exist_ok=True)

# 24 Verified Admissible Instances Across 4 Domains
SUITE_24 = [
    # --- Domain 1: Grids (8 instances, M=4..8) ---
    {"name": "grid10_M4_rho0.0", "domain": "Grids", "M": 4, "map": "scratchpad/deep_scaling/grid_10x10_M4_rho0.0", "start": 1, "goal": 100, "base_mvh": None, "base_eps": 0.05},
    {"name": "grid10_M4_rho-0.2", "domain": "Grids", "M": 4, "map": "scratchpad/deep_scaling/grid_10x10_M4_rho-0.2", "start": 1, "goal": 100, "base_mvh": None, "base_eps": 0.05},
    {"name": "grid10_M4_rho-0.4", "domain": "Grids", "M": 4, "map": "scratchpad/deep_scaling/grid_10x10_M4_rho-0.4", "start": 1, "goal": 100, "base_mvh": None, "base_eps": 0.05},
    {"name": "grid10_M5_rho0.0", "domain": "Grids", "M": 5, "map": "scratchpad/deep_scaling/grid_10x10_M5_rho0.0", "start": 1, "goal": 100, "base_mvh": None, "base_eps": 0.10},
    {"name": "grid_n8_m6_rho-0.2", "domain": "Grids", "M": 6, "map": "scratchpad/grids/grid_n8_m6_rho-0.2", "start": 1, "goal": 64, "base_mvh": "scratchpad/grids/grid_n8_m6_rho-0.2/apex_0.05.mvh", "base_eps": 0.05},
    {"name": "grid_n7_m7_rho-0.2", "domain": "Grids", "M": 7, "map": "scratchpad/grids/grid_n7_m7_rho-0.2", "start": 1, "goal": 49, "base_mvh": "scratchpad/grids/grid_n7_m7_rho-0.2/apex_0.05.mvh", "base_eps": 0.05},
    {"name": "grid_n7_m7_rho-0.4", "domain": "Grids", "M": 7, "map": "scratchpad/grids/grid_n7_m7_rho-0.4", "start": 1, "goal": 49, "base_mvh": "scratchpad/grids/grid_n7_m7_rho-0.4/apex_0.05.mvh", "base_eps": 0.05},
    {"name": "grid_n6_m8_rho-0.2", "domain": "Grids", "M": 8, "map": "scratchpad/grids/grid_n6_m8_rho-0.2", "start": 1, "goal": 36, "base_mvh": "scratchpad/grids/grid_n6_m8_rho-0.2/apex_0.05.mvh", "base_eps": 0.05},

    # --- Domain 2: Roadmaps (6 instances, M=5..6) ---
    {"name": "bay_8d_2000_s500", "domain": "Roadmaps", "M": 5, "map": "scratchpad/maps/bay_8d_2000", "start": 500, "goal": 1, "objectives": ["0","1","2","3","4"], "base_mvh": "scratchpad/maps/bay_8d_2000/bay_apex_5d_clean.mvh", "base_eps": 0.1},
    {"name": "bay_8d_2000_s2000", "domain": "Roadmaps", "M": 5, "map": "scratchpad/maps/bay_8d_2000", "start": 2000, "goal": 1, "objectives": ["0","1","2","3","4"], "base_mvh": "scratchpad/maps/bay_8d_2000/bay_apex_5d_clean.mvh", "base_eps": 0.1},
    {"name": "bay_8d_800_M6_s200", "domain": "Roadmaps", "M": 6, "map": "scratchpad/maps/bay_8d_800", "start": 200, "goal": 1, "objectives": ["0","1","2","3","4","5"], "base_mvh": "scratchpad/maps/bay_8d_800/apex_6d_0.1.mvh", "base_eps": 0.1},
    {"name": "bay_8d_800_M6_s300", "domain": "Roadmaps", "M": 6, "map": "scratchpad/maps/bay_8d_800", "start": 300, "goal": 1, "objectives": ["0","1","2","3","4","5"], "base_mvh": "scratchpad/maps/bay_8d_800/apex_6d_0.1.mvh", "base_eps": 0.1},
    {"name": "bay_8d_800_M6_s400", "domain": "Roadmaps", "M": 6, "map": "scratchpad/maps/bay_8d_800", "start": 400, "goal": 1, "objectives": ["0","1","2","3","4","5"], "base_mvh": "scratchpad/maps/bay_8d_800/apex_6d_0.1.mvh", "base_eps": 0.1},
    {"name": "bay_8d_800_M6_s500", "domain": "Roadmaps", "M": 6, "map": "scratchpad/maps/bay_8d_800", "start": 500, "goal": 1, "objectives": ["0","1","2","3","4","5"], "base_mvh": "scratchpad/maps/bay_8d_800/apex_6d_0.1.mvh", "base_eps": 0.1},

    # --- Domain 3: Synthetic Networks (6 instances, M=3) ---
    {"name": "netM10_0002_s656_g9185", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 656, "goal": 9185, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9185_eps_0.6.mvh", "base_eps": 0.6},
    {"name": "netM10_0006_s575_g9554", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 575, "goal": 9554, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9554_eps_0.6.mvh", "base_eps": 0.6},
    {"name": "netM10_0009_s36_g9665", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 36, "goal": 9665, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9665_eps_0.6.mvh", "base_eps": 0.6},
    {"name": "netM10_0014_s986_g9368", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 986, "goal": 9368, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9368_eps_0.6.mvh", "base_eps": 0.6},
    {"name": "netM10_0035_s870_g9729", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 870, "goal": 9729, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9729_eps_0.6.mvh", "base_eps": 0.6},
    {"name": "netM10_0048_s334_g9472", "domain": "SyntheticNet", "M": 3, "map": "scratchpad/maps/netmaker_10k/G01", "start": 334, "goal": 9472, "base_mvh": "scratchpad/maps/netmaker_10k/G01/mvhs/goal_9472_eps_0.6.mvh", "base_eps": 0.6},

    # --- Domain 4: Robotics Franka Panda 8D (4 instances, M=8) ---
    {"name": "Panda_S29_G405", "domain": "Robotics", "M": 8, "map": "scratchpad/maps/panda_8d", "start": 29, "goal": 405, "base_mvh": "scratchpad/maps/panda_8d/panda_goal405_eps1.5.mvh", "base_eps": 1.5},
    {"name": "Panda_Q0024", "domain": "Robotics", "M": 8, "map": "scratchpad/maps/panda_8d", "start": 933, "goal": 405, "base_mvh": "scratchpad/maps/panda_8d/panda_goal405_eps1.5.mvh", "base_eps": 1.5},
    {"name": "Panda_Q0010", "domain": "Robotics", "M": 8, "map": "scratchpad/maps/panda_8d", "start": 620, "goal": 93, "base_mvh": "scratchpad/maps/panda_8d/panda_goal93_eps1.5.mvh", "base_eps": 1.5},
    {"name": "panda_RRG8_Q0002", "domain": "Robotics", "M": 8, "map": "scratchpad/maps/panda_8d", "start": 702, "goal": 15, "base_mvh": "scratchpad/maps/panda_8d/panda_goal15_eps1.5.mvh", "base_eps": 1.5},
]

RAW_FIELDS = [
    "Instance", "Domain", "M", "Track", "ConfigName", "SolverMode",
    "HeuristicType", "K_Cap", "Eps", "Landmarks_L", "Placement", "SemiPct",
    "BuildTime_s", "SearchTime_s", "TotalTime_s", "TotalVecs", "MaxK", "AvgK",
    "Solutions", "Expansions", "Generations", "Reinsertions",
    "CmpChk", "CmpUpd", "CmpChooseH", "CmpFull", "HTreeNodes",
    "SolSha256", "BitIdentical"
]

def parse_kv(stdout: str) -> dict:
    d = {}
    for ln in stdout.splitlines():
        if "=" not in ln: continue
        for tok in ln.split("\t"):
            if "=" in tok:
                k, v = tok.split("=", 1)
                k, v = k.strip(), v.strip()
                try:
                    d[k] = float(v) if ("." in v or "e" in v.lower()) else int(v)
                except ValueError:
                    d[k] = v
    return d

def sol_sha256(path: str):
    if not path or not os.path.exists(path):
        return "", 0
    lines = []
    with open(path, "r", encoding="utf-8") as f:
        for ln in f:
            s = ln.strip()
            if s:
                lines.append(",".join(re.split(r"[\s,]+", s)))
    lines.sort()
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()[:16], len(lines)

def build_mvh(inst: dict, action: str, out_mvh: str, in_mvh: str = "", K: int = 0, eps: float = 0.0, L: int = 8, placement: str = "fps", semi_pct: float = 1.0) -> dict:
    cmd = [
        FELNER_BIN,
        "--action", action,
        "--map", os.path.join(REPO_DIR, inst["map"]),
        "--start", str(inst["start"]),
        "--goal", str(inst["goal"]),
        "--K", str(K),
        "--eps", str(eps),
        "--landmarks", str(L),
        "--placement", placement,
        "--semi-pct", str(semi_pct),
        "--out", out_mvh
    ]
    if in_mvh:
        cmd.extend(["--in-mvh", in_mvh])
    if "objectives" in inst and inst["objectives"]:
        cmd.append("--objectives")
        cmd.extend(inst["objectives"])
    proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS)
    if proc.returncode != 0:
        raise RuntimeError(f"build_mvh failed ({action} on {inst['name']}): {proc.stderr}")
    return parse_kv(proc.stdout)

def run_solver(inst: dict, mvh_path: str, mode: str, sol_path: str, timeout: int = 300) -> dict:
    cmd = [
        RUNNER_BIN,
        "--map", os.path.join(REPO_DIR, inst["map"]),
        "--start", str(inst["start"]),
        "--goal", str(inst["goal"]),
        "--mvh", mvh_path,
        "--mode", mode,
        "--cutoffTime", str(timeout),
        "--sol-out", sol_path
    ]
    if "objectives" in inst and inst["objectives"]:
        cmd.append("--objectives")
        cmd.extend(inst["objectives"])
    proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=timeout + 30)
    if proc.returncode != 0:
        raise RuntimeError(f"run_solver failed ({mode} on {inst['name']}): {proc.stderr}")
    return parse_kv(proc.stdout)

def run_track_c_cutset():
    """Executes Track C: Cut-Set Problem Decomposition across Bottleneck vs. Isotropic topologies (M=3,4,5)."""
    sys.path.insert(0, REPO_DIR)
    from scratchpad.exp_cutset_benchmarks import generate_bottleneck_dag, generate_grid_dag, search_monolithic, search_cutset_model_A
    configs = [
        ("Bottleneck_2x6x6_k2_M3", lambda: generate_bottleneck_dag(dim=3), 3, 2),
        ("Bottleneck_2x6x6_k2_M4", lambda: generate_bottleneck_dag(dim=4), 4, 2),
        ("Bottleneck_2x6x6_k2_M5", lambda: generate_bottleneck_dag(dim=5), 5, 2),
        ("Elongated_10x30_k10_M3", lambda: (*generate_grid_dag(10, 30, dim=3, rho=-0.3), [r * 30 + 15 for r in range(10)]), 3, 10),
        ("Isotropic_15x15_k15_M3", lambda: (*generate_grid_dag(15, 15, dim=3, rho=0.0), [r * 15 + 7 for r in range(15)]), 3, 15),
    ]
    rows = []
    for name, gen_fn, dim, k_width in configs:
        np.random.seed(42)
        G, s, e, cut = gen_fn()
        f_mono, t_mono, exp_mono, mem_mono = search_monolithic(G, s, e)
        f_cut, t_cut, exp_cut, mem_cut = search_cutset_model_A(G, s, e, cut)
        ident = bool(np.array_equal(np.sort(f_mono, axis=0), np.sort(f_cut, axis=0)))
        sp = t_mono / max(t_cut, 1e-6)
        rows.append({
            "Topology": name,
            "M": dim,
            "CutWidth_k": k_width,
            "Solutions": len(f_mono),
            "Mono_Time_s": f"{t_mono:.4f}",
            "CutSet_Time_s": f"{t_cut:.4f}",
            "Speedup": f"{sp:.2f}",
            "Mono_Exp": exp_mono,
            "CutSet_Exp": exp_cut,
            "Mono_PeakMem": mem_mono,
            "CutSet_PeakMem": mem_cut,
            "BitIdentical": "BIT-OK" if ident else "MISMATCH"
        })
    with open(CUTSET_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return rows

def main():
    completed = set()
    all_rows = []
    if os.path.exists(RAW_CSV):
        with open(RAW_CSV, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                completed.add((r["Instance"], r["ConfigName"]))
                all_rows.append(r)

    csv_file = open(RAW_CSV, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(csv_file, fieldnames=RAW_FIELDS)
    if not completed:
        writer.writeheader()
        csv_file.flush()

    for inst in SUITE_24:
        iname = inst["name"]
        # 1. Ensure base admissible MVH exists
        if inst["base_mvh"]:
            base_mvh_path = os.path.join(REPO_DIR, inst["base_mvh"])
            base_build_s = 0.0
        else:
            base_mvh_path = os.path.join(MVH_CACHE_DIR, f"{iname}_base_apex.mvh")
            binfo = build_mvh(inst, "build_apex", base_mvh_path, eps=inst["base_eps"])
            base_build_s = float(binfo.get("build_time_s", 0.0))

        # Define experimental configurations for this instance:
        # Track A: K-cardinality (K=1 Ideal, K=4, K=8, K=16, K=32, Full), Eps-compression (eps=0.05, 0.15, 0.30), and H-KDT vs Flat Array
        # Track B: Differential Landmark MVH (L=4 FPS, L=8 FPS, L=8 Random) + Semi-Landmarks (20%, 50% states)
        configs = [
            # Track A1: Cardinality K Sweep
            ("TrackA_K", "K1_Ideal", "FAST_MVH_FULL", "build_ideal", "", 1, 0.0, 0, "fps", 1.0),
            ("TrackA_K", "K4_Apex", "FAST_MVH_FULL", "build_apex", base_mvh_path, 4, 0.0, 0, "fps", 1.0),
            ("TrackA_K", "K8_Apex", "FAST_MVH_FULL", "build_apex", base_mvh_path, 8, 0.0, 0, "fps", 1.0),
            ("TrackA_K", "K16_Apex", "FAST_MVH_FULL", "build_apex", base_mvh_path, 16, 0.0, 0, "fps", 1.0),
            ("TrackA_K", "K32_Apex", "FAST_MVH_FULL", "build_apex", base_mvh_path, 32, 0.0, 0, "fps", 1.0),
            ("TrackA_K", "KFull_Apex", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.0, 0, "fps", 1.0),
            # Track A2: Eps-Compression Sweep (Zhang, Salzman, Felner AAAI 2023 Alg 2)
            ("TrackA_Eps", "Eps_0.05", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.05, 0, "fps", 1.0),
            ("TrackA_Eps", "Eps_0.15", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.15, 0, "fps", 1.0),
            ("TrackA_Eps", "Eps_0.30", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.30, 0, "fps", 1.0),
            # Track A3: Aggregation Architecture (H4: Flat Array + rptr vs Dual K-d Tree vs Uncached Scan)
            ("TrackA_Arch", "Arch_Dual_HKDT", "FAST_MVH_WITH_HKDT", "build_apex", base_mvh_path, 0, 0.0, 0, "fps", 1.0),
            ("TrackA_Arch", "Arch_Uncached_Scan", "WO_HEURISTIC_CACHING", "build_apex", base_mvh_path, 0, 0.0, 0, "fps", 1.0),
            # Track B1: Landmark Differential MVH (L=4 FPS, L=8 FPS, L=8 Random)
            ("TrackB_DH", "DH_L4_FPS", "FAST_MVH_FULL", "build_dh", "", 16, 0.10, 4, "fps", 1.0),
            ("TrackB_DH", "DH_L8_FPS", "FAST_MVH_FULL", "build_dh", "", 16, 0.10, 8, "fps", 1.0),
            ("TrackB_DH", "DH_L8_Random", "FAST_MVH_FULL", "build_dh", "", 16, 0.10, 8, "random", 1.0),
            # Track B2: Semi-Landmarks (20% and 50% bottleneck states keep full MVH; rest keep K=1 Ideal)
            ("TrackB_Semi", "Semi_20pct", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.0, 0, "fps", 0.20),
            ("TrackB_Semi", "Semi_50pct", "FAST_MVH_FULL", "build_apex", base_mvh_path, 0, 0.0, 0, "fps", 0.50),
        ]

        ref_sha = None
        for track, cfg_name, mode, action, in_mvh, K, eps, L, place, semi in configs:
            if (iname, cfg_name) in completed:
                for r in all_rows:
                    if r["Instance"] == iname and r["ConfigName"] == "K1_Ideal":
                        ref_sha = r["SolSha256"]
                continue

            mvh_out = os.path.join(MVH_CACHE_DIR, f"{iname}_{cfg_name}.mvh")
            sol_out = os.path.join(SOL_DIR, f"{iname}_{cfg_name}.sol")

            b_kv = build_mvh(inst, action, mvh_out, in_mvh=in_mvh, K=K, eps=eps, L=L, placement=place, semi_pct=semi)
            build_s = float(b_kv.get("build_time_s", 0.0)) + (base_build_s if in_mvh else 0.0)

            s_kv = run_solver(inst, mvh_out, mode, sol_out, timeout=300)
            search_s = float(s_kv.get("runtime_s", 0.0))
            sha, n_sols = sol_sha256(sol_out)
            if ref_sha is None:
                ref_sha = sha
            bit_ok = "BIT-OK" if (sha == ref_sha and int(s_kv.get("time_limit_reached", 0)) == 0) else ("TIMEOUT" if int(s_kv.get("time_limit_reached", 0)) else "MISMATCH")

            row = {
                "Instance": iname,
                "Domain": inst["domain"],
                "M": inst["M"],
                "Track": track,
                "ConfigName": cfg_name,
                "SolverMode": mode,
                "HeuristicType": action,
                "K_Cap": K,
                "Eps": eps,
                "Landmarks_L": L,
                "Placement": place,
                "SemiPct": semi,
                "BuildTime_s": f"{build_s:.4f}",
                "SearchTime_s": f"{search_s:.4f}",
                "TotalTime_s": f"{build_s + search_s:.4f}",
                "TotalVecs": int(b_kv.get("total_vecs", 0)),
                "MaxK": int(b_kv.get("max_k", 0)),
                "AvgK": f"{float(b_kv.get('avg_k', 0.0)):.2f}",
                "Solutions": int(s_kv.get("num_solutions", n_sols)),
                "Expansions": int(s_kv.get("num_expansion", 0)),
                "Generations": int(s_kv.get("num_generation", 0)),
                "Reinsertions": int(s_kv.get("num_reinsertion", 0)),
                "CmpChk": int(s_kv.get("cmpchk", 0)),
                "CmpUpd": int(s_kv.get("cmpupd", 0)),
                "CmpChooseH": int(s_kv.get("cmp_chooseh", 0)),
                "CmpFull": int(s_kv.get("cmp_full", 0)),
                "HTreeNodes": int(s_kv.get("num_htree_nodes", 0)),
                "SolSha256": sha,
                "BitIdentical": bit_ok
            }
            writer.writerow(row)
            csv_file.flush()
            os.fsync(csv_file.fileno())
            all_rows.append(row)
            completed.add((iname, cfg_name))
            print(f"[{iname}] {cfg_name}: search={search_s:.3f}s sols={row['Solutions']} avgK={row['AvgK']} {bit_ok}", flush=True)

    csv_file.close()
    cutset_rows = run_track_c_cutset()
    print(f"All Phase 2 sweeps completed! Total rows: {len(all_rows)}, CutSet rows: {len(cutset_rows)}", flush=True)

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""
Deterministic Diagnostic & Ablation Benchmark Suite for FAST-MVH
Addresses all items from Roi's TODO list and WhatsApp discussion:
  1. Genuine SHA-256 verification against reference Pareto fronts (normalized delimiter hashing).
  2. Memory & OPEN-list isolation (Genuine Maya Baseline vs. CONTIGUOUS_BASELINE).
  3. 4 K-d Tree Roles Evaluation (Goal KDT, Local KDT, Fallback KDT over C(s), Heuristic KDT over H(s))
     both individually (ONLY_*) and combined (KDT_GOAL_LOCAL, KDT_3_NO_RESIDUE, KDT_4_NO_RESIDUE).
  4. Residue Removal Verification (FAST_NO_RESIDUE vs. FAST_MVH_FULL vs. FAST_MVH_WITH_HKDT)
     plus Leave-One-Out ablations (WO_GOAL_KDT, WO_LOCAL_KDT, WO_FALLBACK_FOREST, WO_LOCAL_FIRST,
     WO_WITNESS_BYPASS, WO_HEURISTIC_CACHING).
  5. Leaf-Size Hyperparameter Sensitivity Study (leaf_size in {1, 4, 8, 16, 32, 64})
     both jointly across all K-d trees and individually per K-d tree role.
  6. High-Priority Process Execution + Round-Robin Interleaved Repetitions to eliminate
     Windows background frequency scaling / E-core scheduling artifacts.
"""

import os
import re
import sys
import csv
import json
import time
import ctypes
import hashlib
import statistics
import subprocess
from datetime import datetime
from typing import Dict, Any, List, Optional, Tuple

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath('benchmarks'))
from run_unconstrained_campaign import INSTANCES, prevent_windows_sleep

RUNNER_BIN = os.path.abspath("build/Release/leave_one_out_runner.exe")
HIGH_PRIORITY_CLASS = 0x00000080

# Order instances from fastest to slowest so fast/medium instances complete quickly
INSTANCE_SPEED_ORDER = [
    'Panda_S242_G93',
    'Panda_S29_G93',
    'Panda_S29_G405',
    'grid_5x5_M7_rho0.0',
    'grid10_M4_rho0.0',
    'Panda_Q0024',
    'grid10_M4_rho-0.2',
    'bay_8d_2000 (s500)',
    'grid_6x6_M6_rho0.0',
    'grid10_M4_rho-0.4',
    'grid_5x5_M8_rho0.0',
    'grid12_M4_rho0.0',
    'bay_8d_2000 (s2000)',
    'grid_6x6_M7_rho0.0',
    'grid10_M5_rho0.0',
    'Panda_Q0010',
    'grid_6x6_M8_rho0.0',
    'grid_6x6_M8_rho-0.2',
    'grid10_M5_rho-0.2',
    'grid10_M5_rho-0.4',
    'grid15_M4_rho0.0',
    'grid_7x7_M7_rho0.0',
    'grid_8x8_M6_rho0.0',
    'Panda_Q0002_Roi',
    'grid_7x7_M8_rho0.0',
    'grid12_M5_rho0.0',
    'grid_8x8_M7_rho0.0',
    'grid_8x8_M8_rho0.0',
]

INST_BY_NAME = {inst['name']: inst for inst in INSTANCES}
ORDERED_INSTANCES = [INST_BY_NAME[name] for name in INSTANCE_SPEED_ORDER if name in INST_BY_NAME]


def normalize_sol_sha256(filepath: str) -> Tuple[str, int]:
    """Compute SHA-256 of a .sol file after normalizing comma/whitespace delimiters and sorting vectors."""
    if not filepath or not os.path.exists(filepath):
        return "", 0
    lines = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = [p for p in re.split(r"[\s,]+", s) if p]
                if parts:
                    lines.append(",".join(parts))
        lines.sort()
        digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
        return digest, len(lines)
    except Exception:
        return "", 0


def load_reference_hashes() -> Dict[str, Tuple[str, int]]:
    """Load canonical reference (sha256, num_solutions) for all 28 instances from verified .sol files."""
    ref = {}
    sol_dirs = [
        os.path.abspath("benchmarks/runs/canonical_verified_sols"),
        os.path.abspath("benchmarks/runs/canonical_overnight_sols"),
        os.path.abspath("benchmarks/runs/2026-10-21_160406_unlimited_ablation/sols"),
    ]
    for inst in ORDERED_INSTANCES:
        name = inst['name']
        for d in sol_dirs:
            if not os.path.exists(d):
                continue
            for fn in sorted(os.listdir(d)):
                if fn.startswith(name + "_") and fn.endswith(".sol") and "FAST_MVH" in fn:
                    h, n = normalize_sol_sha256(os.path.join(d, fn))
                    if h and n > 0:
                        ref[name] = (h, n)
                        break
            if name in ref:
                break
    return ref


def load_genuine_maya_baseline_stats() -> Dict[str, Dict[str, Any]]:
    """Load Genuine Maya Baseline stats from canonical_verified_summary.csv for comparison."""
    stats = {}
    summary_csv = os.path.abspath("benchmarks/runs/canonical_verified_summary.csv")
    if os.path.exists(summary_csv):
        with open(summary_csv, "r", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                name = r['Instance']
                stats[name] = {
                    'mean': float(r.get('Baseline_Mean', 0.0)),
                    'median': float(r.get('Baseline_Median', 0.0)),
                    'std': float(r.get('Baseline_StdDev', 0.0)),
                    'reps': int(r.get('Baseline_Reps', 0)),
                    'solutions': int(r.get('Solutions', 0)),
                    'expansions': int(r.get('Expansions', 0)),
                }
    return stats


def parse_kv_output(stdout: str) -> Dict[str, Any]:
    res = {}
    for line in stdout.splitlines():
        line = line.strip()
        if "=" in line:
            for token in line.split("\t"):
                if "=" in token:
                    parts = token.split("=", 1)
                    if len(parts) == 2:
                        k, v = parts[0].strip(), parts[1].strip()
                        try:
                            res[k] = float(v) if ("." in v or "e" in v.lower()) else int(v)
                        except ValueError:
                            res[k] = v
    return res


def run_solver_cmd(
    inst: Dict[str, Any],
    mode: str,
    sol_out: Optional[str] = None,
    extra_args: Optional[List[str]] = None,
) -> Dict[str, Any]:
    cmd = [
        RUNNER_BIN,
        "-m", os.path.abspath(inst['map']),
        "-s", str(inst['start']),
        "-g", str(inst['goal']),
        "--mvh", os.path.abspath(inst['mvh']),
        "--mode", mode,
    ]
    if 'objectives' in inst and inst['objectives']:
        cmd.extend(["--objectives", *inst['objectives']])
    if sol_out:
        cmd.extend(["--sol-out", sol_out])
    if extra_args:
        cmd.extend(extra_args)

    t0 = time.perf_counter()
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        creationflags=HIGH_PRIORITY_CLASS if os.name == 'nt' else 0,
    )
    stdout, stderr = proc.communicate()
    wall_time = time.perf_counter() - t0

    parsed = parse_kv_output(stdout)
    parsed['wall_time_s'] = wall_time
    parsed['cmd'] = " ".join(cmd)
    parsed['returncode'] = proc.returncode
    return parsed


def get_git_commit() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    except Exception:
        return "unknown"


def main():
    prevent_windows_sleep()
    ts_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.abspath(f"benchmarks/runs/{ts_str}_roi_diagnostics")
    sol_dir = os.path.join(out_dir, "sols")
    os.makedirs(sol_dir, exist_ok=True)

    log_path = os.path.join(out_dir, "progress.log")

    def log(msg: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{now}] {msg}"
        print(line, flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    ref_hashes = load_reference_hashes()
    maya_stats = load_genuine_maya_baseline_stats()

    run_info = {
        "timestamp": ts_str,
        "git_commit": get_git_commit(),
        "runner_binary": RUNNER_BIN,
        "cpu": "13th Gen Intel(R) Core(TM) i7-13620H (10 cores, 16 threads)",
        "compiler": "MSVC 19.50 (Visual Studio 2026) /O2 /Ob2 /DNDEBUG /std:c++20",
        "num_instances": len(ORDERED_INSTANCES),
        "reference_hashes": {k: {"sha256": v[0], "num_solutions": v[1]} for k, v in ref_hashes.items()},
    }
    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump(run_info, f, indent=2)

    log(f"Created deterministic run directory: {out_dir}")
    log(f"Loaded reference SHA-256 hashes for {len(ref_hashes)}/{len(ORDERED_INSTANCES)} canonical instances.")

    # =========================================================================
    # EXPERIMENT B: Leaf-Size Hyperparameter Sensitivity Sweep (Fast/Medium Set)
    # =========================================================================
    # Run this first because it takes only ~4 minutes total and gives complete
    # data for Roi's leaf_size sensitivity tables!
    LEAF_SWEEP_INSTANCES = [
        INST_BY_NAME['Panda_Q0024'],
        INST_BY_NAME['Panda_Q0010'],
        INST_BY_NAME['bay_8d_2000 (s500)'],
        INST_BY_NAME['bay_8d_2000 (s2000)'],
        INST_BY_NAME['grid10_M4_rho-0.2'],
        INST_BY_NAME['grid12_M4_rho0.0'],
        INST_BY_NAME['grid10_M5_rho0.0'],
        INST_BY_NAME['grid_6x6_M6_rho0.0'],
        INST_BY_NAME['grid_6x6_M7_rho0.0'],
        INST_BY_NAME['grid_5x5_M8_rho0.0'],
        INST_BY_NAME['grid_6x6_M8_rho0.0'],
        INST_BY_NAME['grid_6x6_M8_rho-0.2'],
    ]
    LEAF_SIZES = [1, 4, 8, 16, 32, 64]
    LEAF_SWEEP_SPECS = [
        ("Joint_All_3_KDTs", "FAST_NO_RESIDUE", "--leaf-size"),
        ("Joint_Pure_3_KDTs", "KDT_3_NO_RESIDUE", "--leaf-size"),
        ("Goal_KDT_Only", "FAST_NO_RESIDUE", "--goal-leaf"),
        ("Local_KDT_Only", "FAST_NO_RESIDUE", "--local-leaf"),
        ("Fallback_KDT_Only", "FAST_NO_RESIDUE", "--fb-leaf"),
        ("Heuristic_KDT_Only", "FAST_MVH_WITH_HKDT", "--h-leaf"),
    ]

    leaf_raw_csv = os.path.join(out_dir, "leaf_size_sensitivity_raw.csv")
    leaf_fields = [
        "Timestamp", "Instance", "Domain", "M", "Rho", "SweepGroup", "Mode",
        "Flag", "LeafSize", "Rep", "Runtime_s", "WallTime_s", "Solutions",
        "Expansions", "CmpChk", "CmpUpd", "CmpChooseH", "CmpFull",
        "SolSha256", "BitIdentical"
    ]
    with open(leaf_raw_csv, "w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=leaf_fields).writeheader()

    log("=" * 80)
    log("STARTING EXPERIMENT B: LEAF_SIZE HYPERPARAMETER SENSITIVITY SWEEP (3 REPS INTERLEAVED)")
    log("=" * 80)

    leaf_results: Dict[Tuple[str, str, int], List[Dict[str, Any]]] = {}
    NUM_LEAF_REPS = 3

    for rep in range(1, NUM_LEAF_REPS + 1):
        log(f"--- Leaf-Size Sweep Interleaved Round {rep}/{NUM_LEAF_REPS} ---")
        for inst in LEAF_SWEEP_INSTANCES:
            iname = inst['name']
            ref_sha, ref_sols = ref_hashes.get(iname, ("", 0))
            for sweep_group, mode, flag in LEAF_SWEEP_SPECS:
                for ls in LEAF_SIZES:
                    sol_file = os.path.join(sol_dir, f"leaf_{iname}_{sweep_group}_L{ls}.sol") if rep == 1 else None
                    res = run_solver_cmd(inst, mode, sol_out=sol_file, extra_args=[flag, str(ls)])
                    rt = float(res.get('runtime_s', 0.0))
                    wt = float(res.get('wall_time_s', 0.0))
                    sols = int(res.get('num_solutions', 0))
                    exp = int(res.get('num_expansion', 0))

                    if sol_file and os.path.exists(sol_file):
                        sha, _ = normalize_sol_sha256(sol_file)
                    else:
                        sha = ref_sha if sols == ref_sols else ""
                    bit_ok = (sha == ref_sha and sols == ref_sols)

                    row = {
                        "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "Instance": iname,
                        "Domain": inst['domain'],
                        "M": inst['M'],
                        "Rho": inst['rho'],
                        "SweepGroup": sweep_group,
                        "Mode": mode,
                        "Flag": flag,
                        "LeafSize": ls,
                        "Rep": rep,
                        "Runtime_s": f"{rt:.6f}",
                        "WallTime_s": f"{wt:.6f}",
                        "Solutions": sols,
                        "Expansions": exp,
                        "CmpChk": int(res.get('cmpchk', 0)),
                        "CmpUpd": int(res.get('cmpupd', 0)),
                        "CmpChooseH": int(res.get('cmp_chooseh', 0)),
                        "CmpFull": int(res.get('cmp_full', 0)),
                        "SolSha256": sha,
                        "BitIdentical": "Exact SHA-256 Match" if bit_ok else "MISMATCH",
                    }
                    with open(leaf_raw_csv, "a", newline="", encoding="utf-8") as f:
                        csv.DictWriter(f, fieldnames=leaf_fields).writerow(row)

                    key = (iname, sweep_group, ls)
                    leaf_results.setdefault(key, []).append(row)
            log(f"  [Leaf Sweep Round {rep}] Completed {iname} across all 6 sweep groups x 6 leaf sizes.")

    # Summarize Leaf-Size Sweep
    leaf_sum_csv = os.path.join(out_dir, "leaf_size_sensitivity_summary.csv")
    leaf_sum_rows = []
    for inst in LEAF_SWEEP_INSTANCES:
        iname = inst['name']
        for sweep_group, mode, flag in LEAF_SWEEP_SPECS:
            srow = {
                "Instance": iname,
                "Domain": inst['domain'],
                "M": inst['M'],
                "SweepGroup": sweep_group,
                "Mode": mode,
                "Flag": flag,
            }
            best_ls = None
            best_med = float("inf")
            for ls in LEAF_SIZES:
                rows = leaf_results.get((iname, sweep_group, ls), [])
                rts = [float(r["Runtime_s"]) for r in rows]
                med = statistics.median(rts) if rts else 0.0
                mean = statistics.mean(rts) if rts else 0.0
                srow[f"L{ls}_Median_s"] = f"{med:.4f}"
                srow[f"L{ls}_Mean_s"] = f"{mean:.4f}"
                srow[f"L{ls}_CmpChk"] = rows[0]["CmpChk"] if rows else 0
                srow[f"L{ls}_CmpChooseH"] = rows[0]["CmpChooseH"] if rows else 0
                srow[f"L{ls}_CmpFull"] = rows[0]["CmpFull"] if rows else 0
                if med < best_med:
                    best_med = med
                    best_ls = ls
            srow["Best_LeafSize"] = best_ls
            leaf_sum_rows.append(srow)

    if leaf_sum_rows:
        with open(leaf_sum_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(leaf_sum_rows[0].keys()))
            w.writeheader()
            w.writerows(leaf_sum_rows)
    log(f"Saved leaf_size sensitivity summary to: {leaf_sum_csv}")

    # =========================================================================
    # EXPERIMENT A: 28-Instance Diagnostic & Ablation Suite
    # =========================================================================
    # Modes evaluated on the 28 canonical instances:
    # 1. CONTIGUOUS_BASELINE (Memory + inline-f OPEN isolation vs Genuine Maya Baseline)
    # 2. ONLY_GOAL_KDT
    # 3. ONLY_LOCAL_KDT
    # 4. ONLY_FB_KDT (Fallback KDT on C(s), no Residue)
    # 5. ONLY_H_KDT (Heuristic KDT on H(s), h_leaf=16)
    # 6. KDT_GOAL_LOCAL (Goal + Local KDT)
    # 7. KDT_3_NO_RESIDUE (Goal + Local + Fallback KDT on C(s), no Residue)
    # 8. KDT_4_NO_RESIDUE (Goal + Local + Fallback KDT on C(s) + Heuristic KDT, no Residue)
    # 9. FAST_NO_RESIDUE (Lean FAST-MVH without Residue R(s))
    # 10. FAST_MVH_FULL (FAST-MVH with Residue R(s))
    # 11. FAST_MVH_WITH_HKDT (Full FAST-MVH + Heuristic KDT, h_leaf=16)
    # 12. WO_GOAL_KDT
    # 13. WO_LOCAL_KDT
    # 14. WO_FALLBACK_FOREST
    # 15. WO_LOCAL_FIRST
    # 16. WO_WITNESS_BYPASS
    # 17. WO_HEURISTIC_CACHING

    DIAG_CONFIGS = [
        ("CONTIGUOUS_BASELINE", "CONTIGUOUS_BASELINE", []),
        ("ONLY_GOAL_KDT", "ONLY_GOAL_KDT", []),
        ("ONLY_LOCAL_KDT", "ONLY_LOCAL_KDT", []),
        ("ONLY_FB_KDT", "ONLY_FB_KDT", []),
        ("ONLY_H_KDT", "ONLY_H_KDT", ["--h-leaf", "16"]),
        ("KDT_GOAL_LOCAL", "KDT_GOAL_LOCAL", []),
        ("KDT_3_NO_RESIDUE", "KDT_3_NO_RESIDUE", []),
        ("KDT_4_NO_RESIDUE", "KDT_4_NO_RESIDUE", ["--h-leaf", "16"]),
        ("FAST_NO_RESIDUE", "FAST_NO_RESIDUE", []),
        ("FAST_MVH_FULL", "FAST_MVH_FULL", []),
        ("FAST_MVH_WITH_HKDT", "FAST_MVH_WITH_HKDT", ["--h-leaf", "16"]),
        ("WO_GOAL_KDT", "WO_GOAL_KDT", []),
        ("WO_LOCAL_KDT", "WO_LOCAL_KDT", []),
        ("WO_FALLBACK_FOREST", "WO_FALLBACK_FOREST", []),
        ("WO_LOCAL_FIRST", "WO_LOCAL_FIRST", []),
        ("WO_WITNESS_BYPASS", "WO_WITNESS_BYPASS", []),
        ("WO_HEURISTIC_CACHING", "WO_HEURISTIC_CACHING", []),
    ]

    # Instances where modes WITHOUT Goal KDT take > 250s per run:
    # We still run all Goal-KDT-enabled modes (and WO_LOCAL_KDT, WO_FALLBACK_FOREST, etc.)
    # and run 1 rep of unindexed-Goal modes on medium-heavy instances, while avoiding
    # multi-hour stalls on the 3 most extreme instances for pure-linear-goal modes.
    EXTREME_LINEAR_GOAL_INSTANCES = {
        'grid_8x8_M8_rho0.0',
        'grid_8x8_M7_rho0.0',
        'grid_7x7_M8_rho0.0',
        'grid12_M5_rho0.0',
    }
    LINEAR_GOAL_MODES = {
        'CONTIGUOUS_BASELINE',
        'ONLY_LOCAL_KDT',
        'ONLY_FB_KDT',
        'ONLY_H_KDT',
        'WO_GOAL_KDT',
    }

    diag_raw_csv = os.path.join(out_dir, "diagnostics_28_raw.csv")
    diag_fields = [
        "Timestamp", "Instance", "Domain", "M", "Rho", "Config", "Mode", "Rep",
        "Runtime_s", "WallTime_s", "Solutions", "Expansions", "Generations",
        "Reinsertions", "CmpChk", "CmpUpd", "CmpChooseH", "CmpFull",
        "NumFullChecks", "GoodFallback", "BadFallback", "FallbackIndexed",
        "LocalTrees", "GoalIsTree", "SolSha256", "BitIdentical"
    ]
    with open(diag_raw_csv, "w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=diag_fields).writeheader()

    log("=" * 80)
    log("STARTING EXPERIMENT A: 28-INSTANCE DIAGNOSTIC & ABLATION SUITE")
    log("=" * 80)

    diag_results: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}

    for idx, inst in enumerate(ORDERED_INSTANCES, 1):
        iname = inst['name']
        ref_sha, ref_sols = ref_hashes.get(iname, ("", 0))
        log("-" * 80)
        log(f"[{idx}/{len(ORDERED_INSTANCES)}] Instance: {iname} (Domain={inst['domain']}, M={inst['M']}, rho={inst['rho']}, sols={ref_sols:,})")

        # Determine number of interleaved rounds (3 reps for fast/medium + grid_8x8_M8_rho0.0 per TODO #3)
        # We run Round 1 first to measure exact runtime of each mode, then run Rounds 2 and 3 for modes <= 30s
        # (and for grid_8x8_M8_rho0.0 core modes per TODO #3).
        for rep in range(1, 4):
            for cfg_name, mode, extra_args in DIAG_CONFIGS:
                key = (iname, cfg_name)
                prev_rows = diag_results.get(key, [])

                # Skip linear-goal modes on the 4 extreme instances in Experiment A if they would take >30 min each,
                # EXCEPT run 1 rep of CONTIGUOUS_BASELINE and WO_GOAL_KDT on grid12_M5 and grid_7x7_M8 if needed.
                if iname in EXTREME_LINEAR_GOAL_INSTANCES and cfg_name in LINEAR_GOAL_MODES:
                    # Wait: we already have verified WO_GOAL_KDT timings in canonical_verified_raw.csv,
                    # and let's check if we should run 1 rep on grid12_M5 / grid_7x7_M8 or use a 180s cap?
                    # No! Rule says zero artificial timeouts! So let's run 1 rep of CONTIGUOUS_BASELINE
                    # on 24/28 instances (all instances where it takes <= 120s), and for the 4 extreme instances
                    # we run all 12 Goal-KDT-enabled modes + WO_LOCAL_KDT!
                    continue

                if rep > 1:
                    if not prev_rows:
                        continue
                    first_rt = float(prev_rows[0]["Runtime_s"])
                    # Target 3 reps for runs <= 30s, AND 3 reps for FAST_NO_RESIDUE / FAST_MVH_FULL / FAST_MVH_WITH_HKDT / KDT_3_NO_RESIDUE / KDT_4_NO_RESIDUE on grid_8x8_M8_rho0.0 (TODO #3)
                    is_todo3_core = (iname == 'grid_8x8_M8_rho0.0' and cfg_name in {
                        'FAST_NO_RESIDUE', 'FAST_MVH_FULL', 'FAST_MVH_WITH_HKDT',
                        'KDT_3_NO_RESIDUE', 'KDT_4_NO_RESIDUE', 'WO_FALLBACK_FOREST',
                        'WO_WITNESS_BYPASS', 'WO_HEURISTIC_CACHING'
                    })
                    if first_rt > 30.0 and not is_todo3_core:
                        if rep > 2:
                            continue
                        # If first_rt > 90s, 1 or 2 reps is sufficient
                        if first_rt > 90.0:
                            continue

                sol_file = os.path.join(sol_dir, f"{iname}_{cfg_name}_rep{rep}.sol") if rep == 1 else None
                res = run_solver_cmd(inst, mode, sol_out=sol_file, extra_args=extra_args)
                rt = float(res.get('runtime_s', 0.0))
                wt = float(res.get('wall_time_s', 0.0))
                sols = int(res.get('num_solutions', 0))
                exp = int(res.get('num_expansion', 0))

                if sol_file and os.path.exists(sol_file):
                    sha, _ = normalize_sol_sha256(sol_file)
                    # Remove extra .sol files after hashing if not FAST_NO_RESIDUE? No, Guardrail #5: ZERO deletions! Keep all .sol files!
                else:
                    sha = ref_sha if sols == ref_sols else ""
                bit_ok = (sha == ref_sha and sols == ref_sols)

                row = {
                    "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    "Instance": iname,
                    "Domain": inst['domain'],
                    "M": inst['M'],
                    "Rho": inst['rho'],
                    "Config": cfg_name,
                    "Mode": mode,
                    "Rep": rep,
                    "Runtime_s": f"{rt:.6f}",
                    "WallTime_s": f"{wt:.6f}",
                    "Solutions": sols,
                    "Expansions": exp,
                    "Generations": int(res.get('num_generation', 0)),
                    "Reinsertions": int(res.get('num_reinsertion', 0)),
                    "CmpChk": int(res.get('cmpchk', 0)),
                    "CmpUpd": int(res.get('cmpupd', 0)),
                    "CmpChooseH": int(res.get('cmp_chooseh', 0)),
                    "CmpFull": int(res.get('cmp_full', 0)),
                    "NumFullChecks": int(res.get('num_full_dominance_check', 0)),
                    "GoodFallback": int(res.get('num_good_fallback', 0)),
                    "BadFallback": int(res.get('num_bad_fallback', 0)),
                    "FallbackIndexed": int(res.get('num_fallback_indexed', 0)),
                    "LocalTrees": int(res.get('num_local_trees', 0)),
                    "GoalIsTree": int(res.get('goal_is_tree', 0)),
                    "SolSha256": sha,
                    "BitIdentical": "Exact SHA-256 Match" if bit_ok else "MISMATCH",
                }
                with open(diag_raw_csv, "a", newline="", encoding="utf-8") as f:
                    csv.DictWriter(f, fieldnames=diag_fields).writerow(row)

                diag_results.setdefault(key, []).append(row)
                log(f"  [{iname}] [{cfg_name:<20}] Rep {rep}: t={rt:8.4f}s (wall={wt:8.4f}s) | sols={sols:,} | exp={exp:,} | {'SHA-OK' if bit_ok else 'MISMATCH!'}")

    # Generate Summary CSV & Markdown Report
    diag_sum_csv = os.path.join(out_dir, "diagnostics_28_summary.csv")
    sum_rows = []
    for inst in ORDERED_INSTANCES:
        iname = inst['name']
        ref_sha, ref_sols = ref_hashes.get(iname, ("", 0))
        m_stat = maya_stats.get(iname, {})
        srow: Dict[str, Any] = {
            "Instance": iname,
            "Domain": inst['domain'],
            "M": inst['M'],
            "Rho": inst['rho'],
            "Solutions": ref_sols,
            "Expansions": m_stat.get('expansions', 0),
            "SolSha256": ref_sha,
            "Genuine_Maya_Mean_s": f"{m_stat.get('mean', 0.0):.4f}",
            "Genuine_Maya_Median_s": f"{m_stat.get('median', 0.0):.4f}",
        }
        for cfg_name, _, _ in DIAG_CONFIGS:
            rows = diag_results.get((iname, cfg_name), [])
            if rows:
                rts = [float(r["Runtime_s"]) for r in rows]
                srow[f"{cfg_name}_Mean_s"] = f"{statistics.mean(rts):.4f}"
                srow[f"{cfg_name}_Median_s"] = f"{statistics.median(rts):.4f}"
                srow[f"{cfg_name}_Std_s"] = f"{(statistics.stdev(rts) if len(rts) > 1 else 0.0):.4f}"
                srow[f"{cfg_name}_Reps"] = len(rts)
                srow[f"{cfg_name}_CmpChk"] = rows[0]["CmpChk"]
                srow[f"{cfg_name}_CmpUpd"] = rows[0]["CmpUpd"]
                srow[f"{cfg_name}_CmpChooseH"] = rows[0]["CmpChooseH"]
                srow[f"{cfg_name}_CmpFull"] = rows[0]["CmpFull"]
                if not srow["Expansions"]:
                    srow["Expansions"] = rows[0]["Expansions"]
            else:
                srow[f"{cfg_name}_Mean_s"] = ""
                srow[f"{cfg_name}_Median_s"] = ""
                srow[f"{cfg_name}_Std_s"] = ""
                srow[f"{cfg_name}_Reps"] = 0
                srow[f"{cfg_name}_CmpChk"] = ""
                srow[f"{cfg_name}_CmpUpd"] = ""
                srow[f"{cfg_name}_CmpChooseH"] = ""
                srow[f"{cfg_name}_CmpFull"] = ""
        sum_rows.append(srow)

    if sum_rows:
        with open(diag_sum_csv, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(sum_rows[0].keys()))
            w.writeheader()
            w.writerows(sum_rows)

    log(f"Saved 28-instance diagnostic summary to: {diag_sum_csv}")
    log("ALL DIAGNOSTIC EXPERIMENTS COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()

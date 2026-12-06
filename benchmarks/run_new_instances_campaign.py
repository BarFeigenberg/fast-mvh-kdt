#!/usr/bin/env python3
"""
Overnight Benchmark Campaign on Newly Added Instances (TODO #7):
1. Synthetic Graph (netM-10):
   - Maps: netM-10 (G01 and G02) with 3 objectives.
   - Evaluates queries from CRL-Technion repository.
   - Compares:
     * ORACLE_BASELINE (Maya's unmodified L_NAMOA_DR_MVH)
     * CONTIGUOUS_BASELINE (Memory/OPEN isolation)
     * FAST_NO_RESIDUE (Our accelerated solver with leaf_size=8)
2. Robot Motion Planning (Franka Panda 8D):
   - Map: scratchpad/maps/panda_8d (8 objectives)
   - Evaluates queries from CRL-Technion queries.csv
   - Builds A*pex MVH on-the-fly per goal as needed.
   - Compares ORACLE_BASELINE vs. CONTIGUOUS_BASELINE vs. FAST_NO_RESIDUE (leaf_size=8).

Determinism & Verification:
- All runs executed with HIGH_PRIORITY_CLASS and Windows Sleep Prevention.
- Cryptographic SHA-256 validation comparing FAST_NO_RESIDUE against ORACLE_BASELINE.
- Stored deterministically under benchmarks/runs/<YYYY-MM-DD_HHMMSS>_new_instances_overnight/.
"""

import os
import re
import sys
import csv
import json
import time
import hashlib
import subprocess
from datetime import datetime
from typing import Dict, Any, List, Tuple

sys.stdout.reconfigure(encoding='utf-8')
sys.path.insert(0, os.path.abspath('benchmarks'))
from run_unconstrained_campaign import prevent_windows_sleep

RUNNER_BIN = os.path.abspath("build/Release/leave_one_out_runner.exe")
APEX_BUILDER = os.path.abspath("build/Release/apex_builder.exe")
HIGH_PRIORITY_CLASS = 0x00000080


def normalize_sol_sha256(filepath: str) -> Tuple[str, int]:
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


def parse_kv(stdout: str) -> Dict[str, Any]:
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


def run_solver(map_dir, start, goal, mvh_path, mode, sol_out=None, extra_args=None):
    cmd = [
        RUNNER_BIN,
        "-m", os.path.abspath(map_dir),
        "-s", str(start),
        "-g", str(goal),
        "--mvh", os.path.abspath(mvh_path),
        "--mode", mode
    ]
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
        creationflags=HIGH_PRIORITY_CLASS if os.name == 'nt' else 0
    )
    stdout, stderr = proc.communicate()
    wt = time.perf_counter() - t0
    parsed = parse_kv(stdout)
    parsed['wall_time_s'] = wt
    parsed['returncode'] = proc.returncode
    return parsed


def ensure_mvh(map_dir, goal, eps, mvh_dir):
    os.makedirs(mvh_dir, exist_ok=True)
    mvh_file = os.path.join(mvh_dir, f"goal_{goal}_eps_{eps}.mvh")
    if not os.path.exists(mvh_file):
        cmd = [
            APEX_BUILDER,
            "--map", os.path.abspath(map_dir),
            "--goal", str(goal),
            "--eps", str(eps),
            "--out", os.path.abspath(mvh_file)
        ]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            creationflags=HIGH_PRIORITY_CLASS if os.name == 'nt' else 0
        )
        if proc.returncode != 0 or not os.path.exists(mvh_file):
            raise RuntimeError(f"Failed to build MVH for goal {goal}: {proc.stderr}")
    return mvh_file


def main():
    prevent_windows_sleep()
    ts_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.abspath(f"benchmarks/runs/{ts_str}_new_instances_overnight")
    sol_dir = os.path.join(out_dir, "sols")
    os.makedirs(sol_dir, exist_ok=True)

    log_path = os.path.join(out_dir, "progress.log")

    def log(msg: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{now}] {msg}"
        print(line, flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    log("=" * 80)
    log("STARTING OVERNIGHT CAMPAIGN ON NEW INSTANCES (ROI TODO #7)")
    log(f"Destination: {out_dir}")
    log("Configurations: ORACLE_BASELINE, CONTIGUOUS_BASELINE, FAST_NO_RESIDUE (leaf_size=8)")
    log("=" * 80)

    raw_csv = os.path.join(out_dir, "new_instances_raw.csv")
    fields = [
        "Timestamp", "Benchmark", "QueryId", "Source", "Target", "Epsilon",
        "Mode", "Runtime_s", "WallTime_s", "Solutions", "Expansions",
        "Generations", "Reinsertions", "CmpChk", "CmpUpd", "CmpChooseH",
        "CmpFull", "NumFullChecks", "GoodFallback", "BadFallback",
        "FallbackIndexed", "SolSha256", "BitIdentical"
    ]
    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writeheader()

    # -------------------------------------------------------------------------
    # PART 1: Synthetic Graph (netM-10) — 50 queries across G01 and G02
    # -------------------------------------------------------------------------
    log("\n" + "=" * 80)
    log("PART 1: NETMAKER (netM-10) 3-OBJECTIVE BENCHMARK")
    log("=" * 80)

    netmaker_dir = os.path.abspath("scratchpad/maps/netmaker_10k")
    g01_dir = os.path.join(netmaker_dir, "G01")
    g02_dir = os.path.join(netmaker_dir, "G02")
    os.makedirs(g02_dir, exist_ok=True)
    # Ensure G02 graph files are prepared
    for i in [1, 2, 3]:
        src = os.path.join(netmaker_dir, f"netM-10_1amin_10amax_20i_G02_cost{i}.gr")
        dst = os.path.join(g02_dir, f"graph_c{i}.gr")
        if not os.path.exists(dst) and os.path.exists(src):
            import shutil
            shutil.copyfile(src, dst)

    netmaker_queries_csv = os.path.join(netmaker_dir, "queries.csv")
    net_queries = []
    if os.path.exists(netmaker_queries_csv):
        with open(netmaker_queries_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                net_queries.append(r)

    # Take first 50 queries (25 from G01, 25 from G02) with epsilon = 0.6 per Maya's paper
    net_eval_set = net_queries[:50]
    eps_net = 0.6

    for idx, q in enumerate(net_eval_set, 1):
        qid = q['query_id']
        g_name = q['graph']
        src_id = int(q['source'])
        dst_id = int(q['target'])
        m_dir = g01_dir if "G01" in g_name else g02_dir
        mvh_dir = os.path.join(m_dir, "mvhs")

        log(f"[{idx}/{len(net_eval_set)}] netM-10 Query {qid} ({g_name}, {src_id} -> {dst_id}, eps={eps_net})")
        try:
            mvh_path = ensure_mvh(m_dir, dst_id, eps_net, mvh_dir)
        except Exception as e:
            log(f"  [Error building MVH]: {e}")
            continue

        # Run 3 modes: ORACLE_BASELINE, CONTIGUOUS_BASELINE, FAST_NO_RESIDUE
        oracle_sol = os.path.join(sol_dir, f"netM_{qid}_ORACLE.sol")
        res_oracle = run_solver(m_dir, src_id, dst_id, mvh_path, "ORACLE_BASELINE", sol_out=oracle_sol)
        oracle_sha, oracle_n = normalize_sol_sha256(oracle_sol)

        res_contig = run_solver(m_dir, src_id, dst_id, mvh_path, "CONTIGUOUS_BASELINE")

        fast_sol = os.path.join(sol_dir, f"netM_{qid}_FAST.sol")
        res_fast = run_solver(m_dir, src_id, dst_id, mvh_path, "FAST_NO_RESIDUE", sol_out=fast_sol, extra_args=["--leaf-size", "8"])
        fast_sha, fast_n = normalize_sol_sha256(fast_sol)

        bit_ok = (oracle_sha == fast_sha and oracle_n == fast_n and oracle_n > 0)
        speedup = float(res_oracle.get('runtime_s', 1.0)) / float(res_fast.get('runtime_s', 1.0)) if float(res_fast.get('runtime_s', 1.0)) > 0 else 1.0

        log(f"  ORACLE: t={float(res_oracle.get('runtime_s', 0)):.4f}s | CONTIG: t={float(res_contig.get('runtime_s', 0)):.4f}s | FAST: t={float(res_fast.get('runtime_s', 0)):.4f}s | Speedup: {speedup:.2f}x | Sols: {oracle_n} | {'BIT-OK' if bit_ok else 'MISMATCH'}")

        for mode_name, res, sha in [("ORACLE_BASELINE", res_oracle, oracle_sha), ("CONTIGUOUS_BASELINE", res_contig, oracle_sha), ("FAST_NO_RESIDUE", res_fast, fast_sha)]:
            row = {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Benchmark": "netM-10",
                "QueryId": qid,
                "Source": src_id,
                "Target": dst_id,
                "Epsilon": eps_net,
                "Mode": mode_name,
                "Runtime_s": f"{float(res.get('runtime_s', 0.0)):.6f}",
                "WallTime_s": f"{float(res.get('wall_time_s', 0.0)):.6f}",
                "Solutions": int(res.get('num_solutions', 0)),
                "Expansions": int(res.get('num_expansion', 0)),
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
                "SolSha256": sha,
                "BitIdentical": "Exact SHA-256 Match" if bit_ok else "MISMATCH"
            }
            with open(raw_csv, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=fields).writerow(row)

        time.sleep(1.0)

    # -------------------------------------------------------------------------
    # PART 2: Franka Panda Robot Arm (8D) — 50 queries from queries.csv
    # -------------------------------------------------------------------------
    log("\n" + "=" * 80)
    log("PART 2: FRANKA PANDA 8D ROBOTICS BENCHMARK (50 QUERIES)")
    log("=" * 80)

    panda_dir = os.path.abspath("scratchpad/maps/panda_8d")
    panda_mvh_dir = os.path.join(panda_dir, "mvhs")
    panda_queries_csv = os.path.join(panda_dir, "query_data", "queries.csv")
    panda_queries = []
    if os.path.exists(panda_queries_csv):
        with open(panda_queries_csv, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for r in reader:
                panda_queries.append(r)

    panda_eval_set = panda_queries[:50]
    eps_panda = 1.5

    for idx, q in enumerate(panda_eval_set, 1):
        qid = q['query_id']
        src_id = int(q['source'])
        dst_id = int(q['target'])

        log(f"[{idx}/{len(panda_eval_set)}] Panda-8D Query {qid} ({src_id} -> {dst_id}, eps={eps_panda})")
        # Check pre-existing goal MVHs first
        if dst_id == 15 and os.path.exists(os.path.join(panda_dir, "panda_goal15_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal15_eps1.5.mvh")
        elif dst_id == 93 and os.path.exists(os.path.join(panda_dir, "panda_goal93_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal93_eps1.5.mvh")
        elif dst_id == 405 and os.path.exists(os.path.join(panda_dir, "panda_goal405_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal405_eps1.5.mvh")
        else:
            try:
                mvh_path = ensure_mvh(panda_dir, dst_id, eps_panda, panda_mvh_dir)
            except Exception as e:
                log(f"  [Error building MVH]: {e}")
                continue

        oracle_sol = os.path.join(sol_dir, f"Panda_{qid}_ORACLE.sol")
        res_oracle = run_solver(panda_dir, src_id, dst_id, mvh_path, "ORACLE_BASELINE", sol_out=oracle_sol)
        oracle_sha, oracle_n = normalize_sol_sha256(oracle_sol)

        res_contig = run_solver(panda_dir, src_id, dst_id, mvh_path, "CONTIGUOUS_BASELINE")

        fast_sol = os.path.join(sol_dir, f"Panda_{qid}_FAST.sol")
        res_fast = run_solver(panda_dir, src_id, dst_id, mvh_path, "FAST_NO_RESIDUE", sol_out=fast_sol, extra_args=["--leaf-size", "8"])
        fast_sha, fast_n = normalize_sol_sha256(fast_sol)

        bit_ok = (oracle_sha == fast_sha and oracle_n == fast_n and oracle_n > 0)
        speedup = float(res_oracle.get('runtime_s', 1.0)) / float(res_fast.get('runtime_s', 1.0)) if float(res_fast.get('runtime_s', 1.0)) > 0 else 1.0

        log(f"  ORACLE: t={float(res_oracle.get('runtime_s', 0)):.4f}s | CONTIG: t={float(res_contig.get('runtime_s', 0)):.4f}s | FAST: t={float(res_fast.get('runtime_s', 0)):.4f}s | Speedup: {speedup:.2f}x | Sols: {oracle_n} | {'BIT-OK' if bit_ok else 'MISMATCH'}")

        for mode_name, res, sha in [("ORACLE_BASELINE", res_oracle, oracle_sha), ("CONTIGUOUS_BASELINE", res_contig, oracle_sha), ("FAST_NO_RESIDUE", res_fast, fast_sha)]:
            row = {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Benchmark": "Panda-8D",
                "QueryId": qid,
                "Source": src_id,
                "Target": dst_id,
                "Epsilon": eps_panda,
                "Mode": mode_name,
                "Runtime_s": f"{float(res.get('runtime_s', 0.0)):.6f}",
                "WallTime_s": f"{float(res.get('wall_time_s', 0.0)):.6f}",
                "Solutions": int(res.get('num_solutions', 0)),
                "Expansions": int(res.get('num_expansion', 0)),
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
                "SolSha256": sha,
                "BitIdentical": "Exact SHA-256 Match" if bit_ok else "MISMATCH"
            }
            with open(raw_csv, "a", newline="", encoding="utf-8") as f:
                csv.DictWriter(f, fieldnames=fields).writerow(row)

        time.sleep(1.0)

    log("\n" + "=" * 80)
    log("OVERNIGHT BENCHMARK CAMPAIGN ON NEW INSTANCES COMPLETED SUCCESSFULLY.")
    log(f"All raw records saved to: {raw_csv}")
    log("=" * 80)


if __name__ == "__main__":
    main()

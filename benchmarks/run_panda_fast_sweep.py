#!/usr/bin/env python3
"""
Panda 8D Benchmark: FAST_NO_RESIDUE Sweep across 50 Queries
Runs our full champion FAST algorithm (FAST_NO_RESIDUE, leaf-size=8)
without timeouts across all 50 Franka Panda 8D instances to establish
the baseline performance profile of our optimal algorithm.
"""

import os
import sys
import csv
import time
import ctypes
import subprocess
from datetime import datetime

LEAVE_ONE_OUT_RUNNER = os.path.abspath("build/Release/leave_one_out_runner.exe")
APEX_BUILDER = os.path.abspath("build/Release/apex_builder.exe")
HIGH_PRIORITY_CLASS = 0x00000080

def prevent_windows_sleep():
    if os.name == 'nt':
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000040)
        except Exception as e:
            print(f"[Warning] Could not set Windows execution state: {e}", flush=True)

def parse_kv(text: str) -> dict:
    res = {}
    for line in text.splitlines():
        for tok in line.split('\t'):
            if '=' in tok:
                k, v = tok.strip().split('=', 1)
                res[k.strip()] = v.strip()
    return res

def ensure_mvh(map_dir, goal, eps, mvh_dir):
    os.makedirs(mvh_dir, exist_ok=True)
    mvh_file = os.path.join(mvh_dir, f"goal_{goal}_eps_{eps}.mvh")
    if not os.path.exists(mvh_file):
        t0 = time.perf_counter()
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
        t_build = time.perf_counter() - t0
        if proc.returncode != 0 or not os.path.exists(mvh_file):
            raise RuntimeError(f"Failed to build MVH for goal {goal}: {proc.stderr}")
        print(f"    [MVH Built for goal {goal} in {t_build:.2f}s]", flush=True)
    return mvh_file

def main():
    prevent_windows_sleep()
    ts_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.abspath(f"benchmarks/runs/{ts_str}_panda_fast_sweep")
    sol_dir = os.path.join(out_dir, "sols")
    os.makedirs(sol_dir, exist_ok=True)

    log_path = os.path.join(out_dir, "progress.log")
    raw_csv = os.path.join(out_dir, "panda_fast_sweep_raw.csv")

    def log(msg: str):
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{now}] {msg}"
        print(line, flush=True)
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(line + "\n")

    log("=" * 80)
    log("STARTING PANDA 8D FULL FAST_NO_RESIDUE SWEEP (50 QUERIES, NO TIMEOUT)")
    log(f"Destination directory: {out_dir}")
    log("Mode: FAST_NO_RESIDUE (Leaf Size = 8)")
    log("=" * 80)

    fields = [
        "Timestamp", "Benchmark", "QueryId", "Source", "Target", "Epsilon",
        "Mode", "Runtime_s", "WallTime_s", "Solutions", "Expansions",
        "Generations", "Reinsertions", "CmpChk", "CmpUpd", "CmpChooseH",
        "CmpFull", "NumFullChecks", "GoodFallback", "BadFallback",
        "FallbackIndexed", "SolFile"
    ]
    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        csv.DictWriter(f, fieldnames=fields).writeheader()

    panda_dir = os.path.abspath("scratchpad/maps/panda_8d")
    panda_mvh_dir = os.path.join(panda_dir, "mvhs")
    panda_queries_csv = os.path.join(panda_dir, "query_data", "queries.csv")

    queries = []
    with open(panda_queries_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for r in reader:
            queries.append(r)

    eval_set = queries[:50]
    eps = 1.5

    total_t0 = time.perf_counter()

    for idx, q in enumerate(eval_set, 1):
        qid = q['query_id']
        src_id = int(q['source'])
        dst_id = int(q['target'])

        log(f"[{idx:02d}/50] Panda-8D Query {qid} ({src_id} -> {dst_id}, eps={eps})")

        # Check existing goal MVHs
        if dst_id == 15 and os.path.exists(os.path.join(panda_dir, "panda_goal15_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal15_eps1.5.mvh")
        elif dst_id == 93 and os.path.exists(os.path.join(panda_dir, "panda_goal93_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal93_eps1.5.mvh")
        elif dst_id == 405 and os.path.exists(os.path.join(panda_dir, "panda_goal405_eps1.5.mvh")):
            mvh_path = os.path.join(panda_dir, "panda_goal405_eps1.5.mvh")
        else:
            try:
                mvh_path = ensure_mvh(panda_dir, dst_id, eps, panda_mvh_dir)
            except Exception as e:
                log(f"  [ERROR building MVH for goal {dst_id}]: {e}")
                continue

        sol_file = os.path.join(sol_dir, f"Panda_{qid}_FAST.sol")
        cmd = [
            LEAVE_ONE_OUT_RUNNER,
            "-m", panda_dir,
            "-s", str(src_id),
            "-g", str(dst_id),
            "--mvh", mvh_path,
            "--mode", "FAST_NO_RESIDUE",
            "--sol-out", sol_file,
            "--leaf-size", "8"
        ]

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
        rt = float(parsed.get('runtime_s', wt))
        sols = int(parsed.get('num_solutions', 0))
        exp = int(parsed.get('num_expansion', 0))
        gen = int(parsed.get('num_generation', 0))

        log(f"  --> FAST_NO_RESIDUE: t={rt:.4f}s (wall={wt:.2f}s) | Sols: {sols:,} | Exp: {exp:,} | Gen: {gen:,}")

        row = {
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Benchmark": "Panda-8D",
            "QueryId": qid,
            "Source": src_id,
            "Target": dst_id,
            "Epsilon": eps,
            "Mode": "FAST_NO_RESIDUE",
            "Runtime_s": f"{rt:.6f}",
            "WallTime_s": f"{wt:.6f}",
            "Solutions": sols,
            "Expansions": exp,
            "Generations": gen,
            "Reinsertions": int(parsed.get('num_reinsertion', 0)),
            "CmpChk": int(parsed.get('cmpchk', 0)),
            "CmpUpd": int(parsed.get('cmpupd', 0)),
            "CmpChooseH": int(parsed.get('cmp_chooseh', 0)),
            "CmpFull": int(parsed.get('cmp_full', 0)),
            "NumFullChecks": int(parsed.get('num_full_dominance_check', 0)),
            "GoodFallback": int(parsed.get('num_good_fallback', 0)),
            "BadFallback": int(parsed.get('num_bad_fallback', 0)),
            "FallbackIndexed": int(parsed.get('num_fallback_indexed', 0)),
            "SolFile": sol_file
        }
        with open(raw_csv, "a", newline="", encoding="utf-8") as f:
            csv.DictWriter(f, fieldnames=fields).writerow(row)

    total_elapsed = time.perf_counter() - total_t0
    log("=" * 80)
    log(f"PANDA 8D FAST SWEEP COMPLETED in {total_elapsed:.2f}s ({total_elapsed/60:.2f} mins)")
    log(f"All raw records saved to: {raw_csv}")
    log("=" * 80)

if __name__ == "__main__":
    main()

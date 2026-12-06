#!/usr/bin/env python3
"""
Master Offline Campaign Runner for the Multi-Playground MVH Cardinality Survey.
Executes Phases B (M=2 deep) -> C (M=3 deep) -> D (M=4..6 scaling) in one
resilient process with Windows sleep prevention, atomic CSV checkpointing,
tiered differential timeouts, and continuous Ariel summary generation.
"""
import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
MANIFEST = os.path.join(REPO, "benchmarks", "instances", "mvh_survey", "manifest.json")
SUMMARIZER = os.path.join(os.path.dirname(__file__), "summarize_for_ariel.py")

CREATE_NO_WINDOW = 0x08000000
HIGH_PRIORITY_CLASS = 0x00000080
FLAGS = (CREATE_NO_WINDOW | HIGH_PRIORITY_CLASS) if os.name == "nt" else 0


def prevent_sleep():
    if os.name == "nt":
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001 | 0x00000040)
        except Exception:
            pass


def get_git_hash() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=REPO, text=True).strip()
    except Exception:
        return "unknown"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--phases", default="B,C,D")
    ap.add_argument("--max-tasks", type=int, default=0, help="0 = run all tasks")
    ap.add_argument("--resume", action="store_true", help="Skip tasks already present in raw_results.csv")
    args = ap.parse_args()

    prevent_sleep()
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = args.out_dir or os.path.join(REPO, "benchmarks", "runs", f"{ts}_mvh_scaling_study")
    cache_dir = os.path.join(out_dir, "bmvh_cache")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(cache_dir, exist_ok=True)

    raw_csv = os.path.join(out_dir, "raw_results.csv")
    log_path = os.path.join(out_dir, "campaign.log")

    with open(MANIFEST, "r", encoding="utf-8") as f:
        man = json.load(f)

    # Save deterministic run_info.json
    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": ts,
            "git_commit": get_git_hash(),
            "runner": RUNNER,
            "phases": args.phases,
            "k_ladder": [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192, 0],
        }, f, indent=2)

    tasks = []
    want_phases = set(p.strip().upper() for p in args.phases.split(","))

    def add_task(phase, domain, map_id, map_dir, qfile, M, gmode, solvers,
                 search_to, build_to, apex_eps, dh_L, dh_act, dh_eps, dh_cap, max_q=0):
        if phase not in want_phases:
            return
        tasks.append({
            "phase": phase, "domain": domain, "map_id": map_id, "map_dir": map_dir,
            "qfile": qfile, "M": M, "gmode": gmode, "solvers": solvers,
            "search_to": search_to, "build_to": build_to, "apex_eps": apex_eps,
            "dh_L": dh_L, "dh_act": dh_act, "dh_eps": dh_eps, "dh_cap": dh_cap,
            "max_q": max_q
        })

    solvers_m2_small = "BOA_FAST,BOBA_1C,BOBA_2C,L_BOA_MVH,BOBA_MVH_1C,BOBA_MVH_2C,EAGER_MVH,FAST3"
    solvers_m2_big   = "BOA_FAST,BOBA_2C,L_BOA_MVH,BOBA_MVH_2C"
    solvers_m3_fast  = "FAST3,FAST3_HKDT,EAGER_MVH"
    solvers_mhi      = "FAST3,FAST3_HKDT,EAGER_MVH"

    # Build ordered task queue: B (M=2) -> C (M=3) -> D (M=4..6)
    for g in man.get("grids", []):
        M = g["M"]
        sz = g["size"]
        rho = float(g.get("rho", 0.0))
        is_giant = ("200x200" in sz or "40x40" in sz)
        if abs(rho - (-0.3)) < 1e-6 and (is_giant or M >= 4):
            continue
        if M == 2:
            if "200x200" in sz:
                add_task("B", "Grids", g["id"], g["dir"], g["queries"], 2, "directed",
                         solvers_m2_big, 25, 35, "0.02,0.05,0.15", 6, 3, 0.05, 512, 1)
            elif "100x100" in sz:
                add_task("B", "Grids", g["id"], g["dir"], g["queries"], 2, "directed",
                         solvers_m2_big, 25, 35, "0.02,0.05,0.15", 8, 4, 0.02, 1024, 2)
            else:
                add_task("B", "Grids", g["id"], g["dir"], g["queries"], 2, "directed",
                         solvers_m2_small, 25, 35, "0.0,0.01,0.05", 8, 4, 0.02, 1024, 0)
        elif M == 3:
            if "40x40" in sz:
                add_task("C", "Grids", g["id"], g["dir"], g["queries"], 3, "directed",
                         solvers_m3_fast, 25, 35, "0.05,0.15,0.30", 6, 3, 0.10, 512, 1)
            elif "25x25" in sz:
                add_task("C", "Grids", g["id"], g["dir"], g["queries"], 3, "directed",
                         solvers_m3_fast, 25, 35, "0.05,0.15,0.30", 8, 4, 0.05, 1024, 3)
            else:
                add_task("C", "Grids", g["id"], g["dir"], g["queries"], 3, "directed",
                         solvers_m3_fast, 25, 35, "0.0,0.05,0.15", 8, 4, 0.05, 1024, 0)
        else:
            is_large_d = ("12x12" in sz or "16x16" in sz or "10x10" in sz or (M >= 5 and "8x8" in sz))
            add_task("D", "Grids", g["id"], g["dir"], g["queries"], M, "directed",
                     solvers_mhi, 35, 50,
                     "0.05,0.15,0.30" if is_large_d else "0.0,0.05,0.15,0.30",
                     6, 3, 0.15, 512, 2)

    mai_arch_cnt = {}
    for m in man.get("movingai", []):
        arch = m.get("arch", "other")
        c = mai_arch_cnt.get(arch, 0)
        limit = 2 if arch in ("city", "random") else 1
        if c >= limit:
            continue
        mai_arch_cnt[arch] = c + 1
        big = m["V"] >= 5000
        mq = 2 if (big or int(max(m["M_list"])) >= 4) else (3 if m["V"] > 1200 else 0)
        for M in m["M_list"]:
            ph = "B" if M == 2 else ("C" if M == 3 else "D")
            add_task(ph, "MovingAI", m["id"], m["dir"], m["queries"], M, "directed",
                     (solvers_m2_big if big else solvers_m2_small) if M == 2 else solvers_m3_fast,
                     35 if M >= 4 else 25, 50 if M >= 4 else 35,
                     "0.0,0.05,0.15" if M <= 3 else "0.05,0.15,0.30",
                     6, 3, 0.05 if M <= 3 else 0.15, 1024 if M <= 3 else 512,
                     2 if M >= 4 else mq)

    for r in man.get("robotics", []):
        rv = r.get("V", 1000)
        for M in r["M_list"]:
            ph = "B" if M == 2 else ("C" if M == 3 else "D")
            mq = 2 if (M >= 4 or rv >= 5000) else (3 if rv > 1200 else 0)
            add_task(ph, "Robotics", r["id"], r["dir"], r["queries"], M, "directed",
                     solvers_m2_small if M == 2 else solvers_mhi,
                     35 if M >= 4 else 25, 50 if M >= 4 else 35,
                     "0.0,0.05,0.15,0.30", 6, 3, 0.05 if M <= 3 else 0.15,
                     1024 if M <= 3 else 512, mq)

    for nw in man.get("networks", []):
        for M in nw["M_list"]:
            ph = "B" if M == 2 else ("C" if M == 3 else "D")
            is_nm = "NetMaker" in nw["id"]
            mq = 2 if (is_nm or M >= 4) else (3 if "2000" in nw["id"] else 0)
            add_task(ph, "Networks", nw["id"], nw["dir"], nw["queries"], M, "directed",
                     (solvers_m2_big if is_nm else solvers_m2_small) if M == 2 else solvers_mhi,
                     35 if M >= 4 else 25, 50 if (is_nm or M >= 4) else 35,
                     "0.0,0.05,0.15,0.30", 6, 3,
                     0.05 if M <= 3 else 0.15, 1024 if M <= 3 else 512, mq)

    for u in man.get("us_roads_sub", []):
        for M in u["M_list"]:
            ph = "C" if M == 3 else "D"
            add_task(ph, "US_Roads", u["id"], u["dir"], u["queries"], M, "directed",
                     solvers_mhi, 35 if M >= 4 else 25, 50 if M >= 4 else 35,
                     "0.0,0.05,0.15,0.30" if M == 3 else "0.05,0.15,0.30",
                     6, 3, 0.10 if M == 3 else 0.20, 512, 2 if M >= 4 else 3)

    for u in man.get("us_roads_full", []):
        V = u["V"]
        for M in u["M_list"]:
            ph = "B" if M == 2 else ("C" if M == 3 else "D")
            if V > 100000:
                if M == 2:
                    add_task(ph, "US_Roads", u["id"], u["dir"], u["queries"], M, "directed",
                             solvers_m2_big, 35, 50, "0.05,0.15,0.30", 6, 3, 0.25, 256, 2)
                else:
                    add_task(ph, "US_Roads", u["id"], u["dir"], u["queries"], M, "directed",
                             solvers_m3_fast, 35, 50, "0.15,0.30,0.50", 4, 2, 0.35, 128, 2)
            elif V > 1200:
                add_task(ph, "US_Roads", u["id"], u["dir"], u["queries"], M, "directed",
                         solvers_m2_big if M == 2 else solvers_m3_fast,
                         25, 35, "0.0,0.05,0.15", 6, 3, 0.10, 512, 2)
            else:
                add_task(ph, "US_Roads", u["id"], u["dir"], u["queries"], M, "directed",
                         solvers_m2_small if M == 2 else solvers_mhi,
                         35 if M >= 4 else 25, 50 if M >= 4 else 35, "0.0,0.05,0.15,0.30", 6, 3,
                         0.05 if M <= 3 else 0.15, 1024 if M <= 3 else 512, 2 if M >= 4 else 0)

    tasks.sort(key=lambda t: ("BCD".index(t["phase"]), t["domain"], t["map_id"], t["M"]))

    tasks_V = {}
    for g in man.get("grids", []): tasks_V[g["id"]] = 0
    for u in man.get("us_roads_full", []): tasks_V[u["id"]] = u["V"]

    if args.max_tasks > 0:
        tasks = tasks[:args.max_tasks]

    print(f"[CAMPAIGN START] dir={out_dir} tasks={len(tasks)} phases={args.phases}", flush=True)

    import csv as _csv
    done_pairs = set()
    if args.resume and os.path.exists(raw_csv):
        with open(raw_csv, "r", encoding="utf-8") as rf:
            for row in _csv.DictReader(rf):
                done_pairs.add((row["map_id"], int(row["M"])))

    t_campaign0 = time.perf_counter()
    completed = 0
    failed = 0

    with open(log_path, "a", encoding="utf-8") as logf:
        for idx, t in enumerate(tasks, 1):
            if (t["map_id"], int(t["M"])) in done_pairs:
                continue
            objs = [str(i) for i in range(t["M"])]
            cmd = [
                RUNNER,
                "--map", t["map_dir"],
                "--map-id", t["map_id"],
                "--domain", t["domain"],
                "--graph-mode", t["gmode"],
                "--queries-file", t["qfile"],
                *(["--max-queries", str(t["max_q"])] if t.get("max_q", 0) > 0 else []),
                "--heuristics", "apex,dh",
                "--solvers", t["solvers"],
                "--k-ladder", "1,2,4,8,16,32,64,128,256,512,1024,2048,4096,8192,0",
                "--apex-eps", t["apex_eps"],
                "--dh-landmarks", str(t["dh_L"]),
                "--dh-active", str(t["dh_act"]),
                "--dh-eps", str(t["dh_eps"]),
                "--dh-kdt-cap", str(t["dh_cap"]),
                "--timeout", str(t["search_to"]),
                "--build-timeout", str(t["build_to"]),
                *([] if tasks_V.get(t["map_id"], 0) > 100000 else ["--cache-dir", cache_dir]),
                "--out-csv", raw_csv,
                "--fail-on-mismatch",
                "--objectives", *objs
            ]
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=600)
                dt = time.perf_counter() - t0
                rc = p.returncode
                err_txt = p.stderr.strip()[:120]
                status = "OK" if rc == 0 else "ERR"
            except subprocess.TimeoutExpired:
                dt = time.perf_counter() - t0
                rc = 124
                err_txt = ""
                status = "TASK_TIMEOUT (>600s)"

            if rc == 0:
                completed += 1
            elif rc != 124:
                failed += 1
            msg = f"[{idx}/{len(tasks)} P={t['phase']}] {t['map_id']} M={t['M']} {status} ({dt:.1f}s)"
            if rc != 0 and err_txt:
                msg += f" err={err_txt}"
            logf.write(msg + "\n")
            logf.flush()
            if idx == 1 or idx % 10 == 0 or idx == len(tasks) or rc != 0:
                print(msg, flush=True)

            # Regenerate Ariel's summary periodically (every 10 tasks or at phase boundaries)
            if idx % 10 == 0 or idx == len(tasks):
                if os.path.exists(raw_csv):
                    subprocess.run([sys.executable, SUMMARIZER, "--raw-csv", raw_csv, "--out-dir", out_dir],
                                   capture_output=True, text=True, creationflags=FLAGS)

    total_dt = time.perf_counter() - t_campaign0
    print(f"[CAMPAIGN DONE] dir={out_dir} ok={completed}/{len(tasks)} failed={failed} elapsed={total_dt:.1f}s")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Overnight Extended-Timeout Classic APEX + FAST-MO-DH V4 Sweep (No EAGER_MVH):
  Block A: Extended-timeout recovery (180s-240s) on heavy grids that timed out at 25s
           (grid_100x100, grid_200x200, grid_40x40 M=3, grid_25x25 M=3 all queries).
  Block B: Deeper query coverage (4-5 queries/map) on real US Road maps (BAY, NY,
           Philadelphia, Austin, ChicagoRegional), MovingAI, NetMaker_10k, and M=4
           comparing Classic APEX vs V4 DH (eager + lazy).
"""
import argparse
import csv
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
SUMMARIZER_ARIEL = os.path.join(os.path.dirname(__file__), "summarize_for_ariel.py")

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


def load_manifest_lookup() -> dict:
    with open(MANIFEST, "r", encoding="utf-8") as f:
        man = json.load(f)
    return {x["id"]: x for v in man.values() if isinstance(v, list) for x in v}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--resume", action="store_true")
    args = ap.parse_args()

    prevent_sleep()
    by_id = load_manifest_lookup()

    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = args.out_dir or os.path.join(REPO, "benchmarks", "runs", f"{ts}_overnight_extended")
    os.makedirs(out_dir, exist_ok=True)
    raw_csv = os.path.join(out_dir, "raw_results.csv")
    log_path = os.path.join(out_dir, "campaign.log")

    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": ts,
            "git_commit": get_git_hash(),
            "mode": "overnight_extended_apex_and_dh_v4",
            "k_ladder": [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 0],
        }, f, indent=2)

    tasks = []

    def add(block, dom, mid, M, solvers, max_q, apex_eps, dh_L, dh_act, dh_eps, search_to, build_to, py_to=2400):
        if mid not in by_id:
            return
        e = by_id[mid]
        tasks.append({
            "block": block, "domain": dom, "map_id": mid, "dir": e["dir"], "qfile": e["queries"],
            "M": M, "solvers": solvers, "max_q": max_q, "apex_eps": apex_eps,
            "dh_L": dh_L, "dh_act": dh_act, "dh_eps": dh_eps,
            "search_to": search_to, "build_to": build_to, "py_to": py_to,
        })

    s_m2_big = "BOA_FAST,BOBA_2C,L_BOA_MVH,BOBA_MVH_2C"
    s_m2_std = "BOA_FAST,BOBA_1C,BOBA_2C,L_BOA_MVH,BOBA_MVH_1C,BOBA_MVH_2C"
    s_m3_hi  = "FAST3,FAST3_HKDT"

    # Block A: Extended-timeout recovery on heavy grids (180s-240s)
    add("A", "Grids", "grid_100x100_M2_rho0.0", 2, s_m2_big, 0, "0.02,0.05", 16, 6, 0.02, 180, 240, 3600)
    add("A", "Grids", "grid_100x100_M2_rho-0.6", 2, s_m2_big, 0, "0.02,0.05", 16, 6, 0.02, 180, 240, 3600)
    add("A", "Grids", "grid_200x200_M2_rho0.0", 2, s_m2_big, 2, "0.05,0.15", 8, 4, 0.05, 240, 240, 3600)
    add("A", "Grids", "grid_200x200_M2_rho-0.6", 2, s_m2_big, 2, "0.05,0.15", 8, 4, 0.05, 240, 240, 3600)
    add("A", "Grids", "grid_25x25_M3_rho0.0", 3, s_m3_hi, 0, "0.0,0.05,0.15", 16, 6, 0.02, 180, 240, 2400)
    add("A", "Grids", "grid_25x25_M3_rho-0.6", 3, s_m3_hi, 0, "0.0,0.05,0.15", 16, 6, 0.02, 180, 240, 2400)
    add("A", "Grids", "grid_40x40_M3_rho0.0", 3, s_m3_hi, 2, "0.05,0.15,0.30", 8, 4, 0.10, 180, 240, 2400)
    add("A", "Grids", "grid_40x40_M3_rho-0.6", 3, s_m3_hi, 2, "0.05,0.15,0.30", 8, 4, 0.10, 180, 240, 2400)

    # Block B: Deeper query sweeps on Real US Roads, MovingAI, Networks, and M=4
    for mid in ("US_BAY_full", "US_NY_full"):
        add("B", "US_Roads", mid, 2, s_m2_big, 4, "0.05,0.15,0.30", 8, 4, 0.15, 120, 240, 2400)
        add("B", "US_Roads", mid, 3, s_m3_hi, 4, "0.10,0.25,0.50", 6, 3, 0.25, 120, 240, 2400)

    for mid in ("US_Philadelphia", "US_Austin", "US_ChicagoRegional"):
        add("B", "US_Roads", mid, 2, s_m2_big, 5, "0.0,0.02,0.05", 16, 6, 0.02, 120, 240, 2400)
        add("B", "US_Roads", mid, 3, s_m3_hi, 5, "0.0,0.05,0.15", 16, 6, 0.02, 120, 240, 2400)

    for mid in ("MAI_city_Moscow_0_1024", "MAI_random_random512-25-5", "MAI_room_64room_000", "MAI_dao_lak201d"):
        sol2 = s_m2_std if mid in ("MAI_room_64room_000", "MAI_dao_lak201d") else s_m2_big
        eps2 = "0.0,0.02" if mid in ("MAI_room_64room_000", "MAI_dao_lak201d") else "0.02,0.05"
        add("B", "MovingAI", mid, 2, sol2, 5, eps2, 16, 6, 0.02, 120, 240, 2400)
        add("B", "MovingAI", mid, 3, s_m3_hi, 5, "0.0,0.05,0.15", 16, 6, 0.05, 120, 240, 2400)

    add("B", "Networks", "NetMaker_10k_G01", 2, s_m2_big, 4, "0.0,0.02,0.05", 16, 6, 0.02, 180, 240, 2400)
    add("B", "Networks", "NetMaker_10k_G01", 3, s_m3_hi, 4, "0.0,0.05,0.15", 16, 6, 0.05, 180, 240, 2400)

    for dom, mid in (("Grids", "grid_16x16_M4_rho-0.6"), ("Grids", "grid_12x12_M4_rho-0.6"), ("MovingAI", "MAI_dao_arena")):
        add("B", dom, mid, 4, s_m3_hi, 4, "0.0,0.05,0.15", 16, 6, 0.05, 180, 240, 2400)

    done_pairs = set()
    if args.resume and os.path.exists(raw_csv):
        with open(raw_csv, "r", encoding="utf-8") as rf:
            for row in csv.DictReader(rf):
                done_pairs.add((row["map_id"], int(row["M"])))

    print(f"[OVERNIGHT START] dir={out_dir} tasks={len(tasks)}", flush=True)
    t_all0 = time.perf_counter()
    completed = 0
    failed = 0

    with open(log_path, "a", encoding="utf-8") as logf:
        for idx, t in enumerate(tasks, 1):
            if (t["map_id"], t["M"]) in done_pairs:
                continue
            objs = [str(i) for i in range(t["M"])]
            cmd = [
                RUNNER,
                "--map", t["dir"],
                "--map-id", t["map_id"],
                "--domain", t["domain"],
                "--graph-mode", "directed",
                "--queries-file", t["qfile"],
                *(["--max-queries", str(t["max_q"])] if t["max_q"] > 0 else []),
                "--heuristics", "apex,dh,dh_lazy",
                "--solvers", t["solvers"],
                "--k-ladder", "1,2,4,8,16,32,64,128,256,512,0",
                "--apex-eps", t["apex_eps"],
                "--dh-landmark-mode", "mo_fps",
                "--dh-landmarks", str(t["dh_L"]),
                "--dh-active", str(t["dh_act"]),
                "--dh-eps", str(t["dh_eps"]),
                "--dh-max-reps", "0",
                "--dh-kdt-cap", "512",
                "--timeout", str(t["search_to"]),
                "--build-timeout", str(t["build_to"]),
                "--out-csv", raw_csv,
                "--fail-on-mismatch",
                "--objectives", *objs,
            ]
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=t["py_to"])
                dt = time.perf_counter() - t0
                rc = p.returncode
                err_txt = p.stderr.strip()[:140]
                status = "OK" if rc == 0 else f"ERR(rc={rc})"
            except subprocess.TimeoutExpired:
                dt = time.perf_counter() - t0
                rc = 124
                err_txt = ""
                status = "TASK_TIMEOUT"

            if rc == 0:
                completed += 1
            else:
                failed += 1
            msg = f"[{idx}/{len(tasks)} B={t['block']}] {t['map_id']} M={t['M']} {status} ({dt:.1f}s)"
            if rc != 0 and err_txt:
                msg += f" err={err_txt}"
            logf.write(msg + "\n")
            logf.flush()
            print(msg, flush=True)

            if idx % 5 == 0 or idx == len(tasks):
                if os.path.exists(raw_csv):
                    subprocess.run([sys.executable, SUMMARIZER_ARIEL, "--raw-csv", raw_csv, "--out-dir", out_dir],
                                   capture_output=True, text=True, creationflags=FLAGS)

    dt_all = time.perf_counter() - t_all0
    print(f"[OVERNIGHT DONE] dir={out_dir} ok={completed}/{len(tasks)} failed={failed} elapsed={dt_all:.1f}s", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

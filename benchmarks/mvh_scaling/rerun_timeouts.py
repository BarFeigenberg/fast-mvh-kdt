#!/usr/bin/env python3
"""
Rerun all timed-out tasks from:
  1) Overnight Extended Classic APEX + V4 DH Sweep (2026-12-01_122447_overnight_extended + grid_40x40 M=3)
  2) DH Deep-Dive (2026-11-30_235157_dh_deep_dive Exp 1, Exp 2, Exp 3)

Splits multi-heuristic sweeps into per-heuristic sub-tasks with extended
search timeouts (600s-900s for Group 1, 120s for Group 2) and generous process
timeouts (5400s-7200s) so no process is prematurely terminated mid-sweep.
"""
import argparse
import csv
import ctypes
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
MANIFEST = os.path.join(REPO, "benchmarks", "instances", "mvh_survey", "manifest.json")
SUMMARIZER_ARIEL = os.path.join(os.path.dirname(__file__), "summarize_for_ariel.py")
DH_QDIR = os.path.join(REPO, "benchmarks", "runs", "2026-11-30_235157_dh_deep_dive", "queries")

CREATE_NO_WINDOW = 0x08000000
HIGH_PRIORITY_CLASS = 0x00000080
FLAGS = (CREATE_NO_WINDOW | HIGH_PRIORITY_CLASS) if os.name == "nt" else 0

LAZY_LINE_RE = re.compile(
    r"\[DH_LAZY\]\s+map=(\S+)\s+M=(\d+)\s+q=(\S+)\s+K=(\d+)\s+solver=(\S+)\s+"
    r"eval=(\d+)\s+V=(\d+)\s+eval_f=(\d+)\s+eval_b=(\d+)\s+hits=(\d+)\s+"
    r"offline_ms=([0-9.\-]+)\s+init_ms=([0-9.\-]+)\s+search_ms=([0-9.\-]+)"
)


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
    args = ap.parse_args()

    prevent_sleep()
    by_id = load_manifest_lookup()

    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = args.out_dir or os.path.join(REPO, "benchmarks", "runs", f"{ts}_timeout_recovery")
    os.makedirs(out_dir, exist_ok=True)
    log_path = os.path.join(out_dir, "campaign.log")

    ov_csv = os.path.join(out_dir, "overnight_recovered.csv")
    dh_exp1_csv = os.path.join(out_dir, "dh_exp1_recovered.csv")
    dh_exp2_csv = os.path.join(out_dir, "dh_exp2_recovered.csv")
    dh_exp3_csv = os.path.join(out_dir, "dh_exp3_recovered.csv")
    lazy_csv = os.path.join(out_dir, "dh_lazy_eval.csv")

    tasks = []

    def add_ov(mid, dom, M, solvers, heurs, max_q, apex_eps, dh_L, dh_act, dh_eps, sto, bto, pyto):
        e = by_id[mid]
        for hf in heurs:
            tasks.append({
                "group": "overnight", "dst_csv": ov_csv, "map_id": mid, "domain": dom,
                "dir": e["dir"], "qfile": e["queries"], "max_q": max_q, "M": M,
                "heuristics": hf, "solvers": solvers,
                "k_ladder": "1,2,4,8,16,32,64,128,256,512,0",
                "apex_eps": apex_eps, "dh_mode": "mo_fps", "dh_L": dh_L, "dh_act": dh_act,
                "dh_eps": dh_eps, "dh_reps": 0, "dh_cap": 512,
                "search_to": sto, "build_to": bto, "py_to": pyto,
            })

    s_m2 = "BOA_FAST,BOBA_2C,L_BOA_MVH,BOBA_MVH_2C"
    s_m3 = "FAST3,FAST3_HKDT"

    # --- Group 1: Extended Overnight & Study-1 Timeouts (split per heuristic, 600-900s search TO) ---
    add_ov("NetMaker_10k_G01", "Networks", 3, s_m3, ["dh_lazy", "dh", "apex"], 4, "0.0,0.05,0.15", 16, 6, 0.05, 600, 300, 5400)
    add_ov("MAI_dao_arena", "MovingAI", 4, s_m3, ["apex", "dh", "dh_lazy"], 4, "0.0,0.05,0.15", 16, 6, 0.05, 600, 300, 5400)
    add_ov("MAI_room_64room_000", "MovingAI", 3, s_m3, ["apex", "dh", "dh_lazy"], 5, "0.0,0.05,0.15", 16, 6, 0.05, 600, 300, 5400)
    add_ov("MAI_city_Moscow_0_1024", "MovingAI", 3, s_m3, ["apex", "dh", "dh_lazy"], 5, "0.0,0.05,0.15", 16, 6, 0.05, 600, 300, 5400)
    add_ov("grid_40x40_M3_rho-0.6", "Grids", 3, s_m3, ["apex", "dh", "dh_lazy"], 0, "0.05,0.15,0.30", 8, 4, 0.10, 600, 300, 7200)
    add_ov("grid_200x200_M2_rho0.0", "Grids", 2, s_m2, ["apex", "dh", "dh_lazy"], 2, "0.05,0.15", 8, 4, 0.05, 900, 360, 7200)
    add_ov("grid_200x200_M2_rho-0.6", "Grids", 2, s_m2, ["apex", "dh", "dh_lazy"], 2, "0.05,0.15", 8, 4, 0.05, 900, 360, 7200)

    # --- Group 2: DH Deep-Dive Timeouts ---
    def add_dh(group, dst_csv, mid, dom, M, qfile, max_q, heurs, dh_L, dh_act, dh_eps, sto, bto, pyto):
        e = by_id[mid]
        for hf in heurs:
            tasks.append({
                "group": group, "dst_csv": dst_csv, "map_id": mid, "domain": dom,
                "dir": e["dir"], "qfile": qfile, "max_q": max_q, "M": M,
                "heuristics": hf, "solvers": s_m3,
                "k_ladder": "1,4,8,16,32,64,128,0",
                "apex_eps": "0.0,0.05,0.15", "dh_mode": "mo_fps", "dh_L": dh_L,
                "dh_act": dh_act, "dh_eps": dh_eps, "dh_reps": 0, "dh_cap": 512,
                "search_to": sto, "build_to": bto, "py_to": pyto,
            })

    # Exp 1 timeouts
    for mid in ("grid_25x25_M3_rho-0.6", "grid_25x25_M3_rho0.0"):
        add_dh("dh_exp1_V4_L16", dh_exp1_csv, mid, "Grids", 3, by_id[mid]["queries"], 3, ["dh", "dh_lazy"], 16, 6, 0.0, 120, 240, 5400)
    add_dh("dh_exp1_V4_L32", dh_exp1_csv, "grid_25x25_M3_rho-0.6", "Grids", 3, by_id["grid_25x25_M3_rho-0.6"]["queries"], 3, ["dh_lazy"], 32, 8, 0.0, 120, 300, 5400)
    add_dh("dh_exp1_V4_L16", dh_exp1_csv, "MAI_dao_arena", "MovingAI", 3, by_id["MAI_dao_arena"]["queries"], 3, ["dh", "dh_lazy"], 16, 6, 0.0, 120, 240, 5400)
    add_dh("dh_exp1_V4_L16", dh_exp1_csv, "NetMaker_10k_G01", "Networks", 3, by_id["NetMaker_10k_G01"]["queries"], 2, ["dh", "dh_lazy"], 16, 6, 0.01, 120, 240, 5400)

    # Exp 2 timeouts
    for mid in ("grid_25x25_M3_rho-0.6", "grid_25x25_M3_rho0.0"):
        add_dh("dh_exp2_V4_L16", dh_exp2_csv, mid, "Grids", 3, by_id[mid]["queries"], 3, ["apex", "dh", "dh_lazy"], 16, 6, 0.0, 120, 240, 5400)
    add_dh("dh_exp2_V4_L16", dh_exp2_csv, "MAI_dao_arena", "MovingAI", 3, by_id["MAI_dao_arena"]["queries"], 3, ["apex", "dh", "dh_lazy"], 16, 6, 0.0, 120, 240, 5400)
    add_dh("dh_exp2_V4_L16", dh_exp2_csv, "NetMaker_10k_G01", "Networks", 3, by_id["NetMaker_10k_G01"]["queries"], 2, ["apex", "dh", "dh_lazy"], 16, 6, 0.01, 120, 240, 5400)

    # Exp 3 timeouts (50-query amortization)
    for mid in ("MAI_dao_arena", "MAI_room_16room_000"):
        qf = os.path.join(DH_QDIR, f"{mid}_M3_amort.csv")
        if os.path.exists(qf):
            add_dh("dh_exp3_amort", dh_exp3_csv, mid, "MovingAI", 3, qf, 50, ["apex", "dh", "dh_lazy"], 16, 6, 0.0, 120, 300, 7200)

    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": ts,
            "git_commit": get_git_hash(),
            "mode": "timeout_recovery",
            "tasks": len(tasks),
        }, f, indent=2)

    print(f"[RECOVERY START] dir={out_dir} tasks={len(tasks)}", flush=True)
    ok = 0
    failed = 0
    t_all0 = time.perf_counter()

    with open(log_path, "a", encoding="utf-8") as logf:
        for idx, t in enumerate(tasks, 1):
            objs = [str(i) for i in range(t["M"])]
            cmd = [
                RUNNER,
                "--map", t["dir"],
                "--map-id", t["map_id"],
                "--domain", t["domain"],
                "--graph-mode", "directed",
                "--queries-file", t["qfile"],
                *(["--max-queries", str(t["max_q"])] if t["max_q"] > 0 else []),
                "--heuristics", t["heuristics"],
                "--solvers", t["solvers"],
                "--k-ladder", t["k_ladder"],
                "--apex-eps", t["apex_eps"],
                "--dh-landmark-mode", t["dh_mode"],
                "--dh-landmarks", str(t["dh_L"]),
                "--dh-active", str(t["dh_act"]),
                "--dh-eps", str(t["dh_eps"]),
                "--dh-max-reps", str(t["dh_reps"]),
                "--dh-kdt-cap", str(t["dh_cap"]),
                "--timeout", str(t["search_to"]),
                "--build-timeout", str(t["build_to"]),
                "--out-csv", t["dst_csv"],
                "--fail-on-mismatch",
                "--objectives", *objs,
            ]
            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=t["py_to"])
                dt = time.perf_counter() - t0
                rc = p.returncode
                status = "OK" if rc == 0 else f"ERR(rc={rc})"
                stdout_txt = p.stdout
                err_txt = p.stderr.strip()[:120]
            except subprocess.TimeoutExpired:
                dt = time.perf_counter() - t0
                rc = 124
                status = "TASK_TIMEOUT"
                stdout_txt = ""
                err_txt = ""

            if rc == 0:
                ok += 1
            else:
                failed += 1

            # Capture any [DH_LAZY] lines
            if stdout_txt and "[DH_LAZY]" in stdout_txt:
                need_hdr = not os.path.exists(lazy_csv) or os.path.getsize(lazy_csv) == 0
                with open(lazy_csv, "a", newline="", encoding="utf-8") as lf:
                    lw = csv.DictWriter(lf, fieldnames=[
                        "group", "map_id", "M", "query_id", "k_cap", "solver",
                        "eval_states", "V", "eval_f", "eval_b", "eval_pct",
                        "dh_hits", "offline_ms", "init_ms", "search_ms"
                    ])
                    if need_hdr:
                        lw.writeheader()
                    for ln in stdout_txt.splitlines():
                        m = LAZY_LINE_RE.search(ln)
                        if not m:
                            continue
                        mid, M_s, qid, kcap, sol, ev, V, ef, eb, hits, off_ms, init_ms, src_ms = m.groups()
                        pct = 100.0 * float(ev) / max(1.0, float(V))
                        lw.writerow({
                            "group": t["group"], "map_id": mid, "M": M_s, "query_id": qid,
                            "k_cap": kcap, "solver": sol, "eval_states": ev, "V": V,
                            "eval_f": ef, "eval_b": eb, "eval_pct": f"{pct:.2f}",
                            "dh_hits": hits, "offline_ms": off_ms, "init_ms": init_ms, "search_ms": src_ms,
                        })

            msg = f"[{idx}/{len(tasks)} {t['group']}] {t['map_id']} M={t['M']} {t['heuristics']} {status} ({dt:.1f}s)"
            if rc != 0 and err_txt:
                msg += f" err={err_txt}"
            logf.write(msg + "\n")
            logf.flush()
            print(msg, flush=True)

    if os.path.exists(ov_csv):
        subprocess.run([sys.executable, SUMMARIZER_ARIEL, "--raw-csv", ov_csv, "--out-dir", out_dir],
                       capture_output=True, text=True, creationflags=FLAGS)

    dt_all = time.perf_counter() - t_all0
    print(f"[RECOVERY DONE] dir={out_dir} ok={ok}/{len(tasks)} failed={failed} elapsed={dt_all:.1f}s", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

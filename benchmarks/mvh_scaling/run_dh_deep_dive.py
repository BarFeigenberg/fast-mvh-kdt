#!/usr/bin/env python3
"""
Queued Offline FAST-MO-DH V4 Deep-Dive Benchmark Suite:
  Exp 1: V3 (fps_sum, L=6) vs V4 (mo_fps, L=16 & L=32, tight eps, knee reps)
  Exp 2: Eager DH vs Lazy On-Demand DH vs APEX vs SVH (M=2, 3, 4)
  Exp 3: Multi-Query Amortization (50-100 queries/map, NO APEX cache reuse)

Strictly excludes EAGER_MVH and logs deterministic artifacts + live report updates.
"""
import argparse
import collections
import csv
import ctypes
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
MANIFEST = os.path.join(REPO, "benchmarks", "instances", "mvh_survey", "manifest.json")
SUMMARIZER = os.path.join(os.path.dirname(__file__), "summarize_dh_deep_dive.py")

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
    by_id = {}
    for k, v in man.items():
        if isinstance(v, list):
            for entry in v:
                by_id[entry["id"]] = entry
    return by_id


def first_gr_file(map_dir: str) -> str:
    grs = sorted(f for f in os.listdir(map_dir) if f.endswith(".gr"))
    if not grs:
        raise FileNotFoundError(f"No .gr files found in {map_dir}")
    return os.path.join(map_dir, grs[0])


def infer_num_vertices(map_dir: str, entry: dict) -> int:
    if entry.get("V"):
        return int(entry["V"])
    obj0 = first_gr_file(map_dir)
    max_node = 0
    with open(obj0, "r", encoding="utf-8") as f:
        for ln in f:
            if ln.startswith("p sp "):
                parts = ln.split()
                if len(parts) >= 3:
                    return int(parts[2])
            elif ln.startswith("a "):
                parts = ln.split()
                if len(parts) >= 3:
                    u, v = int(parts[1]), int(parts[2])
                    if u > max_node:
                        max_node = u
                    if v > max_node:
                        max_node = v
    return max_node if max_node > 0 else 1000


def generate_connected_queries(map_dir: str, out_qfile: str, q_count: int, seed: int = 2026) -> int:
    if os.path.exists(out_qfile) and os.path.getsize(out_qfile) > 0:
        with open(out_qfile, "r", encoding="utf-8") as f:
            existing = sum(1 for ln in f if ln.strip() and not ln.startswith("query_id"))
        if existing >= q_count:
            return existing

    os.makedirs(os.path.dirname(out_qfile), exist_ok=True)
    obj0 = first_gr_file(map_dir)
    V = 0
    max_node = 0
    adj = collections.defaultdict(list)
    with open(obj0, "r", encoding="utf-8") as f:
        for ln in f:
            if ln.startswith("p sp "):
                V = int(ln.split()[2])
            elif ln.startswith("a "):
                _, u, v, _ = ln.split()
                ui, vi = int(u), int(v)
                adj[ui].append(vi)
                if ui > max_node:
                    max_node = ui
                if vi > max_node:
                    max_node = vi
    if V == 0:
        V = max_node

    active_nodes = [u for u in range(1, V + 1) if adj[u]]
    if not active_nodes:
        raise RuntimeError(f"No connected edges in {obj0}")

    rng = random.Random(seed)
    pairs = []
    seen = set()
    attempts = 0
    max_attempts = q_count * 40
    while len(pairs) < q_count and attempts < max_attempts:
        attempts += 1
        s = rng.choice(active_nodes)
        # Single BFS from s
        dist = {s: 0}
        dq = collections.deque([s])
        while dq:
            u = dq.popleft()
            du = dist[u] + 1
            for v in adj[u]:
                if v not in dist:
                    dist[v] = du
                    dq.append(v)
        if len(dist) < 4:
            continue
        max_d = max(dist.values())
        min_hops = max(2, int(0.25 * max_d))
        cands = [u for u, d in dist.items() if d >= min_hops and u != s]
        if not cands:
            cands = [u for u in dist.keys() if u != s]
        if not cands:
            continue
        t = rng.choice(cands)
        if (s, t) in seen:
            continue
        seen.add((s, t))
        pairs.append((f"amort_{len(pairs) + 1:03d}", s, t, "long" if dist[t] >= int(0.6 * max_d) else "medium"))

    if not pairs:
        raise RuntimeError(f"Could not generate connected queries for {map_dir}")

    with open(out_qfile, "w", encoding="utf-8") as f:
        f.write("query_id,start,goal,tier\n")
        for qid, s, t, tier in pairs:
            f.write(f"{qid},{s},{t},{tier}\n")
    return len(pairs)


def append_tagged_rows(stage_csv: str, dst_csv: str, exp_name: str, config_name: str):
    if not os.path.exists(stage_csv) or os.path.getsize(stage_csv) == 0:
        return 0
    with open(stage_csv, "r", encoding="utf-8") as fin:
        reader = csv.DictReader(fin)
        raw_fields = list(reader.fieldnames or [])
        rows = [r for r in reader if r.get("solver") != "EAGER_MVH"]
    if not rows:
        return 0
    out_fields = ["exp", "config"] + raw_fields
    need_hdr = (not os.path.exists(dst_csv)) or os.path.getsize(dst_csv) == 0
    with open(dst_csv, "a", newline="", encoding="utf-8") as fout:
        writer = csv.DictWriter(fout, fieldnames=out_fields)
        if need_hdr:
            writer.writeheader()
        for r in rows:
            out_r = {"exp": exp_name, "config": config_name}
            out_r.update(r)
            writer.writerow(out_r)
    return len(rows)


def append_lazy_eval_lines(stdout_text: str, dst_csv: str, exp_name: str, config_name: str):
    need_hdr = (not os.path.exists(dst_csv)) or os.path.getsize(dst_csv) == 0
    fields = [
        "exp", "config", "map_id", "M", "query_id", "k_cap", "solver",
        "eval_states", "V", "eval_f", "eval_b", "eval_pct",
        "dh_hits", "offline_ms", "init_ms", "search_ms"
    ]
    cnt = 0
    with open(dst_csv, "a", newline="", encoding="utf-8") as fout:
        writer = csv.DictWriter(fout, fieldnames=fields)
        if need_hdr:
            writer.writeheader()
        for ln in stdout_text.splitlines():
            m = LAZY_LINE_RE.search(ln)
            if not m:
                continue
            mid, M, qid, kcap, sol, ev, V, ef, eb, hits, off_ms, init_ms, src_ms = m.groups()
            pct = (100.0 * float(ev) / max(1.0, float(V)))
            writer.writerow({
                "exp": exp_name, "config": config_name,
                "map_id": mid, "M": M, "query_id": qid, "k_cap": kcap, "solver": sol,
                "eval_states": ev, "V": V, "eval_f": ef, "eval_b": eb,
                "eval_pct": f"{pct:.2f}", "dh_hits": hits,
                "offline_ms": off_ms, "init_ms": init_ms, "search_ms": src_ms,
            })
            cnt += 1
    return cnt


def load_done_keys(csv_path: str) -> set:
    done = set()
    if not os.path.exists(csv_path) or os.path.getsize(csv_path) == 0:
        return done
    with open(csv_path, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            done.add((r["config"], r["map_id"], int(r["M"])))
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--exps", default="1,2,3")
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    prevent_sleep()
    by_id = load_manifest_lookup()

    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    suffix = "_smoke" if args.smoke else ""
    out_dir = args.out_dir or os.path.join(REPO, "benchmarks", "runs", f"{ts}_dh_deep_dive{suffix}")
    os.makedirs(out_dir, exist_ok=True)
    stage_csv = os.path.join(out_dir, "stage_tmp.csv")
    lazy_eval_csv = os.path.join(out_dir, "dh_lazy_eval.csv")
    log_path = os.path.join(out_dir, "campaign.log")

    want_exps = {e.strip() for e in args.exps.split(",") if e.strip()}

    exp1_maps_m23 = [
        ("grid_50x50_M2_rho-0.6", [2], 3),
        ("grid_50x50_M2_rho0.0", [2], 3),
        ("grid_100x100_M2_rho0.0", [2], 2),
        ("grid_25x25_M3_rho-0.6", [3], 3),
        ("grid_25x25_M3_rho0.0", [3], 3),
        ("MAI_dao_arena", [2, 3], 3),
        ("MAI_room_16room_000", [2, 3], 3),
        ("MAI_maze_maze512-32-0", [2, 3], 2),
        ("MAI_random_random512-10-0", [2, 3], 2),
        ("MAI_city_Berlin_0_1024", [2, 3], 2),
        ("RGG_n500", [2, 3], 3),
        ("RGG_n2000", [2, 3], 3),
        ("NetMaker_10k_G01", [2, 3], 2),
        ("US_Anaheim", [2, 3], 3),
        ("US_ChicagoSketch", [2, 3], 3),
        ("US_Philadelphia", [2, 3], 2),
        ("US_BAY_sub5k", [3], 2),
        ("US_NY_sub5k", [3], 2),
    ]
    heavy_01 = {"grid_100x100_M2_rho0.0", "NetMaker_10k_G01", "US_Philadelphia", "US_BAY_sub5k", "US_NY_sub5k", "MAI_city_Berlin_0_1024", "MAI_random_random512-10-0"}

    if args.smoke:
        exp1_maps_m23 = [("MAI_room_16room_000", [2], 1)]

    exp2_extra_m4 = [
        ("grid_16x16_M4_rho-0.6", 4, 2),
        ("MAI_room_16room_000", 4, 2),
        ("MAI_dao_arena", 4, 2),
        ("RGG_n120", 4, 2),
        ("US_ChicagoSketch", 4, 2),
        ("US_BAY_sub1500", 4, 2),
    ]
    if args.smoke:
        exp2_extra_m4 = [("US_Anaheim", 4, 1)]

    exp3_targets = [
        ("grid_50x50_M2_rho-0.6", 2, 100),
        ("grid_25x25_M3_rho-0.6", 3, 60),
        ("MAI_dao_arena", 2, 100),
        ("MAI_dao_arena", 3, 50),
        ("MAI_room_16room_000", 2, 100),
        ("MAI_room_16room_000", 3, 50),
        ("RGG_n2000", 2, 100),
        ("RGG_n2000", 3, 50),
        ("US_ChicagoSketch", 2, 100),
        ("US_ChicagoSketch", 3, 60),
        ("US_Philadelphia", 2, 60),
        ("US_BAY_sub5k", 3, 50),
    ]
    if args.smoke:
        exp3_targets = [("US_ChicagoSketch", 2, 5)]

    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": ts,
            "git_commit": get_git_hash(),
            "cli_args": sys.argv[1:],
            "smoke": args.smoke,
            "exps": sorted(want_exps),
        }, f, indent=2)

    tasks = []

    def solvers_for(M: int, V: int) -> str:
        if M == 2:
            if V <= 5000:
                return "BOA_FAST,BOBA_1C,BOBA_2C,L_BOA_MVH,BOBA_MVH_1C,BOBA_MVH_2C"
            return "BOA_FAST,BOBA_2C,L_BOA_MVH,BOBA_MVH_2C"
        return "FAST3,FAST3_HKDT"

    # Build Exp 1 tasks
    if "1" in want_exps:
        for mid, m_list, max_q in exp1_maps_m23:
            e = by_id[mid]
            V = infer_num_vertices(e["dir"], e)
            dom = "Grids" if mid.startswith("grid_") else ("MovingAI" if mid.startswith("MAI_") else ("US_Roads" if mid.startswith("US_") else "Networks"))
            for M in m_list:
                # 1. V3_legacy
                tasks.append({
                    "exp": "exp1", "csv": os.path.join(out_dir, "exp1_ablation.csv"),
                    "config": "V3_legacy", "domain": dom, "map_id": mid, "dir": e["dir"],
                    "qfile": e["queries"], "max_q": max_q, "M": M,
                    "heuristics": "apex,dh", "solvers": solvers_for(M, V),
                    "k_ladder": "1,4,8,16,32,64,128,0",
                    "apex_eps": "0.0" if V <= 5000 else ("0.02,0.05" if M == 2 else "0.05,0.15"),
                    "dh_mode": "fps_sum", "dh_L": 6, "dh_act": 3, "dh_eps": 0.05,
                    "dh_reps": 3 if M == 2 else 4, "dh_cap": 1024 if V <= 5000 else 512,
                    "search_to": 25, "build_to": 60, "py_to": 600,
                })
                # 2. V4_L16
                need_01 = (mid in heavy_01) and (mid in {"grid_100x100_M2_rho0.0", "NetMaker_10k_G01"} or M == 3)
                tasks.append({
                    "exp": "exp1", "csv": os.path.join(out_dir, "exp1_ablation.csv"),
                    "config": "V4_L16", "domain": dom, "map_id": mid, "dir": e["dir"],
                    "qfile": e["queries"], "max_q": max_q, "M": M,
                    "heuristics": "dh,dh_lazy", "solvers": solvers_for(M, V),
                    "k_ladder": "1,4,8,16,32,64,128,0",
                    "apex_eps": "0.0",
                    "dh_mode": "mo_fps", "dh_L": 16, "dh_act": 6, "dh_eps": 0.01 if need_01 else 0.0,
                    "dh_reps": 0, "dh_cap": 1024 if V <= 5000 else 512,
                    "search_to": 25, "build_to": 160, "py_to": 900,
                })
                # 3. V4_L32 on V <= 15000
                if V <= 15000:
                    eps32 = 0.02 if (mid in heavy_01 and (M == 3 or V >= 10000)) else (0.01 if mid in heavy_01 else 0.0)
                    tasks.append({
                        "exp": "exp1", "csv": os.path.join(out_dir, "exp1_ablation.csv"),
                        "config": "V4_L32", "domain": dom, "map_id": mid, "dir": e["dir"],
                        "qfile": e["queries"], "max_q": max_q, "M": M,
                        "heuristics": "dh_lazy", "solvers": solvers_for(M, V),
                        "k_ladder": "1,4,8,16,32,64,128,0",
                        "apex_eps": "0.0",
                        "dh_mode": "mo_fps", "dh_L": 32, "dh_act": 8, "dh_eps": eps32,
                        "dh_reps": 0, "dh_cap": 1024 if V <= 5000 else 512,
                        "search_to": 25, "build_to": 180, "py_to": 1200,
                    })

    # Build Exp 2 tasks (Eager vs Lazy vs APEX vs SVH across M=2,3,4)
    if "2" in want_exps:
        exp2_base = [("MAI_room_16room_000", [2], 1)] if args.smoke else exp1_maps_m23
        for mid, m_list, max_q in exp2_base:
            e = by_id[mid]
            V = infer_num_vertices(e["dir"], e)
            dom = "Grids" if mid.startswith("grid_") else ("MovingAI" if mid.startswith("MAI_") else ("US_Roads" if mid.startswith("US_") else "Networks"))
            for M in m_list:
                need_01 = (mid in heavy_01) and (mid in {"grid_100x100_M2_rho0.0", "NetMaker_10k_G01"} or M == 3)
                tasks.append({
                    "exp": "exp2", "csv": os.path.join(out_dir, "exp2_eager_vs_lazy.csv"),
                    "config": "V4_L16", "domain": dom, "map_id": mid, "dir": e["dir"],
                    "qfile": e["queries"], "max_q": max_q, "M": M,
                    "heuristics": "apex,dh,dh_lazy",
                    "solvers": "BOA_FAST,L_BOA_MVH" if M == 2 else "FAST3,FAST3_HKDT",
                    "k_ladder": "1,4,8,16,32,64,128,0",
                    "apex_eps": "0.0" if V <= 5000 else ("0.02,0.05" if M == 2 else "0.05,0.15"),
                    "dh_mode": "mo_fps", "dh_L": 16, "dh_act": 6, "dh_eps": 0.01 if need_01 else 0.0,
                    "dh_reps": 0, "dh_cap": 1024 if V <= 5000 else 512,
                    "search_to": 25, "build_to": 160, "py_to": 900,
                })
        for mid, M, max_q in exp2_extra_m4:
            e = by_id[mid]
            V = infer_num_vertices(e["dir"], e)
            dom = "Grids" if mid.startswith("grid_") else ("MovingAI" if mid.startswith("MAI_") else ("US_Roads" if mid.startswith("US_") else "Networks"))
            tasks.append({
                "exp": "exp2", "csv": os.path.join(out_dir, "exp2_eager_vs_lazy.csv"),
                "config": "V4_L16", "domain": dom, "map_id": mid, "dir": e["dir"],
                "qfile": e["queries"], "max_q": max_q, "M": M,
                "heuristics": "apex,dh,dh_lazy", "solvers": solvers_for(M, V),
                "k_ladder": "1,4,8,16,32,64,128,0",
                "apex_eps": "0.0,0.05,0.15",
                "dh_mode": "mo_fps", "dh_L": 16, "dh_act": 6, "dh_eps": 0.05,
                "dh_reps": 0, "dh_cap": 512,
                "search_to": 30, "build_to": 160, "py_to": 900,
            })

    # Build Exp 3 tasks (Multi-query amortization, NO cache dir for APEX)
    if "3" in want_exps:
        qdir = os.path.join(out_dir, "queries")
        for mid, M, q_count in exp3_targets:
            e = by_id[mid]
            V = infer_num_vertices(e["dir"], e)
            dom = "Grids" if mid.startswith("grid_") else ("MovingAI" if mid.startswith("MAI_") else ("US_Roads" if mid.startswith("US_") else "Networks"))
            qpath = os.path.join(qdir, f"{mid}_M{M}_q{q_count}.csv")
            actual_q = generate_connected_queries(e["dir"], qpath, q_count, seed=2026 + M)
            need_01 = (mid in {"US_Philadelphia", "US_BAY_sub5k"}) or (mid == "MAI_dao_arena" and M == 3)
            tasks.append({
                "exp": "exp3", "csv": os.path.join(out_dir, "exp3_amortization.csv"),
                "config": "amort_V4_L16", "domain": dom, "map_id": mid, "dir": e["dir"],
                "qfile": qpath, "max_q": actual_q, "M": M,
                "heuristics": "apex,dh_lazy",
                "solvers": ("BOA_FAST,L_BOA_MVH" if M == 2 else "FAST3,FAST3_HKDT"),
                "k_ladder": "1,16,32,64,0",
                "apex_eps": "0.0" if V <= 5000 else ("0.01,0.05" if M == 2 else "0.05,0.15"),
                "dh_mode": "mo_fps", "dh_L": 16, "dh_act": 6, "dh_eps": 0.01 if need_01 else 0.0,
                "dh_reps": 0, "dh_cap": 1024 if V <= 5000 else 512,
                "search_to": 20, "build_to": 180, "py_to": 3600,
            })

    done_cache = {
        "exp1": load_done_keys(os.path.join(out_dir, "exp1_ablation.csv")) if args.resume else set(),
        "exp2": load_done_keys(os.path.join(out_dir, "exp2_eager_vs_lazy.csv")) if args.resume else set(),
        "exp3": load_done_keys(os.path.join(out_dir, "exp3_amortization.csv")) if args.resume else set(),
    }

    print(f"[DH QUEUE START] dir={out_dir} tasks={len(tasks)} smoke={args.smoke}", flush=True)
    t_all0 = time.perf_counter()
    completed = 0
    failed = 0
    prev_exp = None

    with open(log_path, "a", encoding="utf-8") as logf:
        for idx, t in enumerate(tasks, 1):
            if prev_exp is not None and t["exp"] != prev_exp:
                subprocess.run([sys.executable, SUMMARIZER, "--out-dir", out_dir],
                               capture_output=True, text=True, creationflags=FLAGS)
            prev_exp = t["exp"]

            if (t["config"], t["map_id"], t["M"]) in done_cache[t["exp"]]:
                continue

            # Truncate staging file cleanly without deleting files
            with open(stage_csv, "w", encoding="utf-8"):
                pass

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
                "--out-csv", stage_csv,
                "--fail-on-mismatch",
                "--objectives", *objs,
            ]

            t0 = time.perf_counter()
            try:
                p = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=t["py_to"])
                dt = time.perf_counter() - t0
                rc = p.returncode
                n_rows = append_tagged_rows(stage_csv, t["csv"], t["exp"], t["config"])
                n_lz = append_lazy_eval_lines(p.stdout, lazy_eval_csv, t["exp"], t["config"])
                err_txt = p.stderr.strip()[:160]
                status = f"OK rows={n_rows} lazy={n_lz}" if rc == 0 else f"ERR(rc={rc})"
            except subprocess.TimeoutExpired:
                dt = time.perf_counter() - t0
                rc = 124
                err_txt = ""
                status = "TASK_TIMEOUT"

            if rc == 0:
                completed += 1
            else:
                failed += 1
            msg = f"[{idx}/{len(tasks)} {t['exp']}/{t['config']}] {t['map_id']} M={t['M']} {status} ({dt:.1f}s)"
            if rc != 0 and err_txt:
                msg += f" err={err_txt}"
            logf.write(msg + "\n")
            logf.flush()
            print(msg, flush=True)

        # Final summary after last experiment
        p_sum = subprocess.run([sys.executable, SUMMARIZER, "--out-dir", out_dir],
                               capture_output=True, text=True, creationflags=FLAGS)
        print(p_sum.stdout.strip(), flush=True)
        if p_sum.returncode != 0:
            print(f"[WARN] Summarizer error: {p_sum.stderr}", flush=True)

    dt_all = time.perf_counter() - t_all0
    print(f"[DH QUEUE DONE] dir={out_dir} ok={completed}/{len(tasks)} failed={failed} elapsed={dt_all:.1f}s", flush=True)
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

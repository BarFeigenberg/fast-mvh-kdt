#!/usr/bin/env python3
"""
Real Engineered Domains: K (Number of Heuristics) vs. Runtime & Expansions Curve
across Base Algorithms (Maya's ORACLE_BASELINE, ONLY_GOAL_KDT, KDT_GOAL_LOCAL,
FAST_MVH_FULL, FAST_MVH_WITH_HKDT).

Exports capped .mvh files via mvh_study_runner.exe (--dump-mvh-dir) across
real non-grid domains (US_Roads, MovingAI, Robotics, Networks), then benchmarks
head-to-head on identical graphs & .mvh files via leave_one_out_runner.exe,
verifies bit-identical Pareto fronts (canonical SHA-256), and plots K vs. runtime.
"""
import argparse
import csv
import ctypes
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STUDY_RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
LOO_RUNNER = os.path.join(REPO, "build", "Release", "leave_one_out_runner.exe")
MANIFEST = os.path.join(REPO, "benchmarks", "instances", "mvh_survey", "manifest.json")

CREATE_NO_WINDOW = 0x08000000
HIGH_PRIORITY_CLASS = 0x00000080
FLAGS = (CREATE_NO_WINDOW | HIGH_PRIORITY_CLASS) if os.name == "nt" else 0

MODES = [
    "ORACLE_BASELINE",
    "ONLY_GOAL_KDT",
    "KDT_GOAL_LOCAL",
    "FAST_MVH_FULL",
    "FAST_MVH_WITH_HKDT",
]

K_CAPS = [1, 2, 4, 8, 16, 32, 64, 128, 0]

# (map_id, M, max_queries, base_eps) -- symmetric/undirected real engineered maps, hard/long queries
TARGETS = [
    # US_Roads (real DIMACS & TNTP road networks)
    ("US_NY_sub5k", 3, 2, 0.05),
    ("US_BAY_sub5k", 3, 2, 0.05),
    ("US_EasternMass", 3, 2, 0.05),
    ("US_Anaheim", 4, 2, 0.05),
    # MovingAI (real game/city maps)
    ("MAI_dao_arena", 3, 2, 0.05),
    ("MAI_dao_arena", 4, 2, 0.10),
    ("MAI_room_16room_000", 3, 2, 0.05),
    ("MAI_city_Berlin_0_1024", 3, 2, 0.05),
    # Robotics (8-DOF Panda RRG & 3D UAV)
    ("Panda_8DOF_RRG", 3, 2, 0.05),
    ("Panda_8DOF_RRG", 4, 2, 0.10),
    ("Robotics_uav_10x10x5", 3, 2, 0.05),
    ("Robotics_uav_10x10x5", 4, 2, 0.10),
    # Networks (Random Geometric Graphs)
    ("RGG_n2000", 3, 2, 0.05),
    ("RGG_n500", 3, 2, 0.05),
    ("RGG_n120", 4, 2, 0.05),
]

KV_RE = re.compile(r"(\w+)=([^\s]+)")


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
    out = {}
    for dom, items in man.items():
        if isinstance(items, list):
            for x in items:
                x = dict(x)
                x.setdefault("domain", dom)
                out[x["id"]] = x
    return out


def load_queries_list(qfile: str, limit: int) -> list:
    out = []
    with open(qfile, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.append((r["query_id"], int(r["start"]), int(r["goal"]), r.get("tier", "")))
    # Prefer hardest/longest queries (at the end of queries.csv)
    return out[-limit:] if len(out) > limit else out


def canonical_sol_sha256(sol_path: str) -> tuple[str, int]:
    vecs = []
    with open(sol_path, "r", encoding="utf-8") as f:
        for ln in f:
            s = ln.strip()
            if not s:
                continue
            parts = tuple(int(x) for x in re.split(r"[,\s]+", s) if x)
            if parts:
                vecs.append(parts)
    vecs.sort()
    h = hashlib.sha256()
    for v in vecs:
        h.update((",".join(map(str, v)) + "\n").encode("utf-8"))
    return h.hexdigest()[:16], len(vecs)


def parse_kv_line(stdout_txt: str) -> dict:
    for ln in reversed(stdout_txt.splitlines()):
        if "num_expansion=" in ln:
            return dict(KV_RE.findall(ln))
    return {}


def dump_mvh_files(entry: dict, M: int, s: int, g: int, eps: float, dump_dir: str, out_csv: str) -> bool:
    os.makedirs(dump_dir, exist_ok=True)
    k_str = ",".join(str(k) for k in K_CAPS)
    objs = [str(i) for i in range(M)]
    cmd = [
        STUDY_RUNNER,
        "--map", entry["dir"],
        "--map-id", entry["id"],
        "--domain", entry["domain"],
        "--graph-mode", "directed",
        "--start", str(s),
        "--goal", str(g),
        "--heuristics", "apex",
        "--solvers", "FAST3",
        "--k-ladder", k_str,
        "--apex-eps", f"{eps}",
        "--timeout", "30",
        "--build-timeout", "120",
        "--dump-mvh-dir", dump_dir,
        "--out-csv", out_csv,
        "--objectives", *objs,
    ]
    try:
        res = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=180, creationflags=FLAGS)
        return res.returncode == 0
    except Exception as e:
        print(f"  [DUMP ERR] {entry['id']} M={M}: {e}", flush=True)
        return False


def run_loo(map_dir: str, mvh_path: str, M: int, start: int, goal: int, mode: str, cutoff: int, sol_path: str) -> dict:
    objs = [str(i) for i in range(M)]
    if os.path.exists(sol_path):
        os.remove(sol_path)
    cmd = [
        LOO_RUNNER,
        "--map", map_dir,
        "--objectives", *objs,
        "--start", str(start),
        "--goal", str(goal),
        "--mvh", mvh_path,
        "--mode", mode,
        "--cutoffTime", str(cutoff),
        "--sol-out", sol_path,
    ]
    t0 = time.perf_counter()
    try:
        res = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=cutoff + 15, creationflags=FLAGS)
        wall_ms = (time.perf_counter() - t0) * 1000.0
        kv = parse_kv_line(res.stdout)
        timed_out = int(kv.get("time_limit_reached", "1" if res.returncode != 0 else "0")) != 0 or (not kv)
        sha, nsol = ("TIMEOUT", 0)
        if not timed_out and os.path.exists(sol_path):
            sha, nsol = canonical_sol_sha256(sol_path)
        return {
            "time_ms": float(kv["runtime_s"]) * 1000.0 if (not timed_out and "runtime_s" in kv) else cutoff * 1000.0,
            "expansions": int(kv.get("num_expansion", 0)) if not timed_out else 0,
            "generations": int(kv.get("num_generation", 0)) if not timed_out else 0,
            "cmpchk": int(kv.get("cmpchk", 0)) if not timed_out else 0,
            "cmpupd": int(kv.get("cmpupd", 0)) if not timed_out else 0,
            "pareto_size": nsol,
            "sha256": sha,
            "timeout": 1 if timed_out else 0,
        }
    except subprocess.TimeoutExpired:
        return {
            "time_ms": cutoff * 1000.0,
            "expansions": 0,
            "generations": 0,
            "cmpchk": 0,
            "cmpupd": 0,
            "pareto_size": 0,
            "sha256": "TIMEOUT",
            "timeout": 1,
        }


def generate_plots_and_summary(raw_csv: str, out_dir: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    with open(raw_csv, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    # Group by (domain, mode, k_cap)
    # Normalize K=0 -> 'max' (plotted at x=256)
    k_order = [1, 2, 4, 8, 16, 32, 64, 128, 0]
    k_labels = ["1\n(SVH)", "2", "4", "8", "16", "32", "64", "128", "max"]
    x_pos = list(range(len(k_order)))
    k_to_x = {k: i for i, k in enumerate(k_order)}

    domains = sorted(set(r["domain"] for r in rows))
    colors = {
        "ORACLE_BASELINE": "#d62728",
        "ONLY_GOAL_KDT": "#ff7f0e",
        "KDT_GOAL_LOCAL": "#9467bd",
        "FAST_MVH_FULL": "#1f77b4",
        "FAST_MVH_WITH_HKDT": "#2ca02c",
    }
    labels = {
        "ORACLE_BASELINE": "Maya Baseline (0 KDT)",
        "ONLY_GOAL_KDT": "+ Goal KDT (1 KDT)",
        "KDT_GOAL_LOCAL": "+ Local KDT (2 KDT)",
        "FAST_MVH_FULL": "FAST-MVH Full (3 KDT)",
        "FAST_MVH_WITH_HKDT": "FAST-MVH + HKDT (4 KDT)",
    }

    # Plot 1: K vs Runtime (median with min-max band) per domain
    ncols = 2
    nrows = (len(domains) + 1) // 2
    fig, axes = plt.subplots(nrows, ncols, figsize=(14, 5 * nrows), squeeze=False)
    for idx, dom in enumerate(domains):
        ax = axes[idx // ncols][idx % ncols]
        for mode in MODES:
            xs, meds, mins, maxs = [], [], [], []
            for k in k_order:
                vals = [
                    float(r["time_ms"])
                    for r in rows
                    if r["domain"] == dom and r["mode"] == mode and int(r["k_cap"]) == k and r["timeout"] == "0"
                ]
                if vals:
                    xs.append(k_to_x[k])
                    meds.append(float(np.median(vals)))
                    mins.append(float(np.min(vals)))
                    maxs.append(float(np.max(vals)))
            if xs:
                ax.plot(xs, meds, marker="o", linewidth=2, color=colors[mode], label=labels[mode])
                ax.fill_between(xs, mins, maxs, color=colors[mode], alpha=0.12)
        ax.set_title(f"{dom}: Runtime vs. K (median & min-max band)", fontsize=12, fontweight="bold")
        ax.set_xticks(x_pos)
        ax.set_xticklabels(k_labels)
        ax.set_xlabel("Heuristic Cap K")
        ax.set_ylabel("Search Time (ms, log scale)")
        ax.set_yscale("log")
        ax.grid(True, which="both", alpha=0.3)
        if idx == 0:
            ax.legend(fontsize=8, loc="best")
    plt.tight_layout()
    plot1 = os.path.join(out_dir, "k_curve_runtime_by_domain.png")
    plt.savefig(plot1, dpi=150)
    plt.close()

    # Summary Markdown: MVH-vs-SVH win rate per mode across all (map_id, M, query_id)
    by_inst_mode = defaultdict(dict)
    mismatches = 0
    for r in rows:
        if r["bit_status"] == "MISMATCH":
            mismatches += 1
        key = (r["domain"], r["map_id"], r["M"], r["query_id"], r["mode"])
        by_inst_mode[key][int(r["k_cap"])] = (float(r["time_ms"]), int(r["timeout"]), int(r["expansions"]))

    md_lines = [
        "# Real Engineered Domains: K vs. Runtime & MVH-vs-SVH Win Rate",
        f"- Total rows: `{len(rows)}` | SHA-256 Mismatches: `{mismatches}`",
        "",
        "## MVH-vs-SVH Win Rate by Base Algorithm (Real Non-Grid Domains)",
        "| Algorithm | Instances Tested | MVH Beats SVH (K>1 < K=1) | Win Rate | Median Best Speedup vs K=1 | Timeouts |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for mode in MODES:
        tested, wins, timeouts = 0, 0, 0
        speedups = []
        for (dom, mid, M, qid, m), kmap in by_inst_mode.items():
            if m != mode or 1 not in kmap:
                continue
            t1, to1, _ = kmap[1]
            timeouts += sum(v[1] for v in kmap.values())
            other = [v[0] for k, v in kmap.items() if k != 1 and v[1] == 0]
            if to1 == 1 and not other:
                continue
            tested += 1
            best_t = min(other) if other else t1
            if best_t < t1:
                wins += 1
            if best_t > 0:
                speedups.append(t1 / best_t)
        wr = (100.0 * wins / tested) if tested else 0.0
        med_spd = float(np.median(speedups)) if speedups else 0.0
        md_lines.append(f"| {labels[mode]} | {tested} | {wins}/{tested} | **{wr:.1f}%** | {med_spd:.2f}x | {timeouts} |")

    md_path = os.path.join(out_dir, "real_domains_k_curve_summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")
    print(f"[DONE] Summary: {md_path}", flush=True)
    print(f"[DONE] Plot:    {plot1}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", type=int, default=30)
    args = ap.parse_args()

    prevent_sleep()
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.join(REPO, "benchmarks", "runs", f"{ts}_real_domains_k_curve")
    os.makedirs(out_dir, exist_ok=True)
    mvh_root = os.path.join(out_dir, "mvh_cache")
    sol_root = os.path.join(out_dir, "sol_tmp")
    os.makedirs(sol_root, exist_ok=True)

    meta = {
        "git_hash": get_git_hash(),
        "cli_args": sys.argv[1:],
        "modes": MODES,
        "k_caps": K_CAPS,
        "targets": TARGETS,
        "cutoff": args.cutoff,
    }
    with open(os.path.join(out_dir, "run_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2)

    lookup = load_manifest_lookup()
    raw_csv = os.path.join(out_dir, "real_domains_k_curve_raw.csv")
    fields = [
        "domain", "map_id", "M", "query_id", "start", "goal", "k_cap",
        "mode", "time_ms", "expansions", "generations", "cmpchk", "cmpupd",
        "pareto_size", "sha256", "timeout", "bit_status",
    ]
    print(f"[START] out_dir={out_dir} targets={len(TARGETS)} modes={len(MODES)} K={K_CAPS}", flush=True)

    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()

        for map_id, M, max_q, eps in TARGETS:
            if map_id not in lookup:
                print(f"[SKIP] {map_id} not in manifest", flush=True)
                continue
            entry = lookup[map_id]
            queries = load_queries_list(entry["queries"], max_q)
            for qid, start, goal, _ in queries:
                dump_dir = os.path.join(mvh_root, f"{map_id}_M{M}_{qid}")
                dummy_csv = os.path.join(dump_dir, "dump.csv")
                print(f"[DUMP] {entry['domain']} / {map_id} M={M} q={qid} (eps={eps})...", flush=True)
                if not dump_mvh_files(entry, M, start, goal, eps, dump_dir, dummy_csv):
                    print(f"  [WARN] dump failed for {map_id} M={M} q={qid}", flush=True)
                    continue
                oracle_sha = None
                for k in K_CAPS:
                    mvh_file = os.path.join(dump_dir, f"{map_id}_M{M}_q1_apex_K{k}.mvh")
                    if not os.path.exists(mvh_file):
                        continue
                    for mode in MODES:
                        sol_file = os.path.join(sol_root, f"{map_id}_M{M}_{qid}_k{k}_{mode}.sol")
                        res = run_loo(entry["dir"], mvh_file, M, start, goal, mode, args.cutoff, sol_file)
                        bit_status = "TIMEOUT"
                        if res["timeout"] == 0:
                            if oracle_sha is None:
                                oracle_sha = res["sha256"]
                                bit_status = "BIT-OK"
                            elif res["sha256"] == oracle_sha:
                                bit_status = "BIT-OK"
                            else:
                                bit_status = "MISMATCH"
                        w.writerow({
                            "domain": entry["domain"],
                            "map_id": map_id,
                            "M": M,
                            "query_id": qid,
                            "start": start,
                            "goal": goal,
                            "k_cap": k,
                            "mode": mode,
                            "time_ms": f"{res['time_ms']:.4f}",
                            "expansions": res["expansions"],
                            "generations": res["generations"],
                            "cmpchk": res["cmpchk"],
                            "cmpupd": res["cmpupd"],
                            "pareto_size": res["pareto_size"],
                            "sha256": res["sha256"],
                            "timeout": res["timeout"],
                            "bit_status": bit_status,
                        })
                        f.flush()
            print(f"[OK] {map_id} M={M}", flush=True)

    generate_plots_and_summary(raw_csv, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

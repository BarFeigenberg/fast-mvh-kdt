#!/usr/bin/env python3
"""
Step 3: Expanded Real Engineered Domains K-Curve & Witness Benchmark (v2).
Covers 24 (map, M) configs across 4 real non-grid domains:
  US_Roads, MovingAI, Robotics, Networks
Fixes v1 artifacts:
  1. Uses --graph-mode maya when dumping .mvh so leave_one_out_runner & mvh_study_runner
     use the bit-identical graph even on directed TNTP/NetMaker maps (0 SHA mismatches).
  2. Verifies SHA-256 strictly WITHIN each (map, M, query, K).
  3. Also benchmarks rebuilt FAST3 vs FAST3_WIT inside mvh_study_runner.exe!
  4. Uses a fixed cohort (carries forward saturated K_max row) for smooth, honest
     Runtime-vs-K and Expansions-vs-K plots, plus a Head-to-Head vs Maya Baseline table.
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

LOO_MODES = [
    "ORACLE_BASELINE",
    "ONLY_GOAL_KDT",
    "KDT_GOAL_LOCAL",
    "FAST_MVH_FULL",
    "FAST_MVH_WITH_HKDT",
]

K_CAPS = [1, 2, 4, 8, 16, 32, 64, 128, 0]

# (map_id, M, max_queries, base_eps)
TARGETS = [
    # US_Roads (8 configs)
    ("US_NY_sub5k", 3, 3, 0.05),
    ("US_BAY_sub5k", 3, 3, 0.05),
    ("US_EasternMass", 3, 3, 0.05),
    ("US_Austin", 3, 3, 0.05),
    ("US_Philadelphia", 3, 3, 0.05),
    ("US_ChicagoSketch", 3, 3, 0.05),
    ("US_ChicagoSketch", 5, 2, 0.10),
    ("US_Anaheim", 4, 3, 0.05),
    # MovingAI (7 configs)
    ("MAI_dao_arena", 3, 3, 0.05),
    ("MAI_dao_arena", 4, 2, 0.10),
    ("MAI_dao_lak201d", 3, 3, 0.05),
    ("MAI_room_16room_000", 3, 3, 0.05),
    ("MAI_room_64room_000", 3, 3, 0.05),
    ("MAI_city_Berlin_0_1024", 3, 2, 0.05),
    ("MAI_maze_maze512-32-0", 3, 3, 0.05),
    # Robotics (5 configs)
    ("Panda_8DOF_RRG", 3, 3, 0.05),
    ("Panda_8DOF_RRG", 4, 3, 0.10),
    ("Robotics_uav_10x10x5", 3, 3, 0.05),
    ("Robotics_uav_10x10x5", 4, 3, 0.10),
    ("Robotics_uav_16x16x6", 3, 3, 0.05),
    # Networks (4 configs)
    ("NetMaker_10k_G01", 3, 3, 0.05),
    ("RGG_n2000", 3, 3, 0.05),
    ("RGG_n500", 3, 3, 0.05),
    ("RGG_n120", 4, 3, 0.05),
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


def canon_domain(raw_dom: str) -> str:
    if raw_dom.startswith("us_roads"):
        return "US_Roads"
    if raw_dom == "movingai":
        return "MovingAI"
    if raw_dom == "robotics":
        return "Robotics"
    if raw_dom == "networks":
        return "Networks"
    return raw_dom


def load_manifest_lookup() -> dict:
    with open(MANIFEST, "r", encoding="utf-8") as f:
        man = json.load(f)
    out = {}
    for dom, items in man.items():
        if isinstance(items, list):
            for x in items:
                x = dict(x)
                x["domain"] = canon_domain(dom)
                out[x["id"]] = x
    return out


def load_queries_list(qfile: str, limit: int) -> list:
    out = []
    with open(qfile, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out.append((r["query_id"], int(r["start"]), int(r["goal"]), r.get("tier", "")))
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


def dump_and_run_study(entry: dict, M: int, qid: str, s: int, g: int, eps: float, dump_dir: str, cutoff: int) -> list[dict]:
    os.makedirs(dump_dir, exist_ok=True)
    stage_csv = os.path.join(dump_dir, "stage.csv")
    if os.path.exists(stage_csv):
        os.remove(stage_csv)
    k_str = ",".join(str(k) for k in K_CAPS)
    objs = [str(i) for i in range(M)]
    cmd = [
        STUDY_RUNNER,
        "--map", entry["dir"],
        "--map-id", entry["id"],
        "--domain", entry["domain"],
        "--graph-mode", "maya",
        "--start", str(s),
        "--goal", str(g),
        "--heuristics", "apex",
        "--solvers", "FAST3,FAST3_WIT",
        "--k-ladder", k_str,
        "--apex-eps", f"{eps}",
        "--timeout", str(cutoff),
        "--build-timeout", "90",
        "--dump-mvh-dir", dump_dir,
        "--out-csv", stage_csv,
        "--objectives", *objs,
    ]
    try:
        res = subprocess.run(cmd, cwd=REPO, capture_output=True, text=True, timeout=180, creationflags=FLAGS)
        if res.returncode != 0:
            print(f"  [WARN] study_runner rc={res.returncode} on {entry['id']} M={M} {qid}", flush=True)
    except subprocess.TimeoutExpired:
        print(f"  [WARN] dump timeout on {entry['id']} M={M} {qid}", flush=True)
    if not os.path.exists(stage_csv):
        return []
    with open(stage_csv, "r", encoding="utf-8") as f:
        return list(csv.DictReader(f))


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


def generate_plots_and_summary(raw_csv: str, study_csv: str, out_dir: str):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    with open(raw_csv, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    def eff_k(k_val: int) -> int:
        return 10**9 if k_val == 0 else k_val

    # Fixed cohort carry-forward per (domain, map_id, M, query_id, mode)
    by_q_mode = defaultdict(list)
    had_to = set()
    mismatches = 0
    for r in rows:
        if r["bit_status"] == "MISMATCH":
            mismatches += 1
        qk = (r["domain"], r["map_id"], r["M"], r["query_id"], r["mode"])
        if r["timeout"] == "1":
            had_to.add(qk)
        else:
            by_q_mode[qk].append(r)

    k_order = [1, 2, 4, 8, 16, 32, 64, 128, 10**9]
    k_labels = ["1\n(SVH)", "2", "4", "8", "16", "32", "64", "128", "max"]
    x_pos = list(range(len(k_order)))

    # Complete fixed-cohort lookup: only queries that never timed out on that mode,
    # or carry-forward last saturated K row for higher K rungs.
    # For fair cross-mode curve comparison: restrict plot cohort to queries solved across ALL 5 modes at K=1..max!
    all_q = set((r["domain"], r["map_id"], r["M"], r["query_id"]) for r in rows)
    clean_q = {q for q in all_q if all((q + (m,)) not in had_to and (q + (m,)) in by_q_mode for m in LOO_MODES)}

    def get_row_at(qk, target_k):
        lst = sorted(by_q_mode[qk], key=lambda r: eff_k(int(r["k_cap"])))
        for r in lst:
            if eff_k(int(r["k_cap"])) == target_k:
                return r
        return lst[-1]  # saturated below target_k -> carry forward exact max_k result

    domains = sorted(set(q[0] for q in clean_q))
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

    # Plot 1: Fixed-Cohort Runtime vs K
    fig, axes = plt.subplots(2, 2, figsize=(14, 10), squeeze=False)
    for idx, dom in enumerate(domains[:4]):
        ax = axes[idx // 2][idx % 2]
        dom_q = [q for q in clean_q if q[0] == dom]
        for mode in LOO_MODES:
            meds, q25, q75 = [], [], []
            for k in k_order:
                vals = [float(get_row_at(q + (mode,), k)["time_ms"]) for q in dom_q]
                meds.append(float(np.median(vals)))
                q25.append(float(np.percentile(vals, 25)))
                q75.append(float(np.percentile(vals, 75)))
            ax.plot(x_pos, meds, marker="o", linewidth=2.2, color=colors[mode], label=labels[mode])
            ax.fill_between(x_pos, q25, q75, color=colors[mode], alpha=0.12)
        ax.set_title(f"{dom} ({len(dom_q)} fixed-cohort queries): Runtime vs. K", fontsize=11, fontweight="bold")
        ax.set_xticks(x_pos)
        ax.set_xticklabels(k_labels)
        ax.set_xlabel("Heuristic Cap K")
        ax.set_ylabel("Search Time (ms, log scale)")
        ax.set_yscale("log")
        ax.grid(True, which="both", alpha=0.3)
        if idx == 0:
            ax.legend(fontsize=8, loc="best")
    plt.tight_layout()
    plot_rt = os.path.join(out_dir, "k_curve_runtime_by_domain_v2.png")
    plt.savefig(plot_rt, dpi=150)
    plt.close()

    # Plot 2: Normalized Expansions vs K (normalized to K=1 = 100%)
    fig, axes = plt.subplots(2, 2, figsize=(14, 10), squeeze=False)
    for idx, dom in enumerate(domains[:4]):
        ax = axes[idx // 2][idx % 2]
        dom_q = [q for q in clean_q if q[0] == dom]
        ratios_by_k = defaultdict(list)
        for q in dom_q:
            e1 = float(get_row_at(q + ("FAST_MVH_FULL",), 1)["expansions"])
            if e1 <= 0:
                continue
            for k in k_order:
                ek = float(get_row_at(q + ("FAST_MVH_FULL",), k)["expansions"])
                ratios_by_k[k].append(100.0 * ek / e1)
        meds = [float(np.median(ratios_by_k[k])) for k in k_order]
        p25 = [float(np.percentile(ratios_by_k[k], 25)) for k in k_order]
        p75 = [float(np.percentile(ratios_by_k[k], 75)) for k in k_order]
        ax.plot(x_pos, meds, marker="s", linewidth=2.4, color="#1f77b4", label="Median % of SVH Expansions")
        ax.fill_between(x_pos, p25, p75, color="#1f77b4", alpha=0.18, label="IQR (25th-75th pct)")
        ax.axhline(100.0, color="#d62728", linestyle="--", linewidth=1.2, alpha=0.7)
        ax.set_title(f"{dom}: Relative Expansions vs. K (SVH = 100%)", fontsize=11, fontweight="bold")
        ax.set_xticks(x_pos)
        ax.set_xticklabels(k_labels)
        ax.set_xlabel("Heuristic Cap K")
        ax.set_ylabel("Expansions (% of K=1)")
        ax.set_ylim(0, 110)
        ax.grid(True, alpha=0.3)
        if idx == 0:
            ax.legend(fontsize=9, loc="best")
    plt.tight_layout()
    plot_exp = os.path.join(out_dir, "k_curve_expansions_by_domain_v2.png")
    plt.savefig(plot_exp, dpi=150)
    plt.close()

    # Head-to-Head Summary: Each Mode vs Maya ORACLE_BASELINE
    by_cell = defaultdict(dict)
    for r in rows:
        by_cell[(r["domain"], r["map_id"], r["M"], r["query_id"], int(r["k_cap"]))][r["mode"]] = r

    md = [
        "# Expanded Real Engineered Domains: K-Curve & Head-to-Head Study (v2)",
        f"- LOO rows: `{len(rows)}` | Fixed-cohort full-sweep queries: `{len(clean_q)}/{len(all_q)}` | Within-K SHA-256 Mismatches: `{mismatches}`",
        "",
        "## 1. Head-to-Head vs. Maya Baseline (`ORACLE_BASELINE`, All Queries & K)",
        "| Solver | Win Rate vs Maya | Median Speedup vs Maya | Max Speedup vs Maya | Timeouts |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for mode in LOO_MODES:
        wins, tot, tos = 0, 0, 0
        spds = []
        for k, mdc in by_cell.items():
            if mode not in mdc:
                continue
            r = mdc[mode]
            if r["timeout"] == "1":
                tos += 1
            if mode == "ORACLE_BASELINE" or "ORACLE_BASELINE" not in mdc:
                continue
            ob = mdc["ORACLE_BASELINE"]
            tot += 1
            if r["timeout"] == "0" and (ob["timeout"] == "1" or float(r["time_ms"]) < float(ob["time_ms"])):
                wins += 1
            if r["timeout"] == "0" and float(r["time_ms"]) > 0:
                spds.append(float(ob["time_ms"]) / float(r["time_ms"]))
        if mode == "ORACLE_BASELINE":
            md.append(f"| {labels[mode]} | — | 1.00x | 1.00x | **{tos}** |")
        else:
            wr = 100.0 * wins / tot if tot else 0.0
            md.append(f"| {labels[mode]} | {wins}/{tot} (**{wr:.1f}%**) | **{np.median(spds):.2f}x** | **{np.max(spds):.2f}x** | **{tos}** |")

    # MVH (K>1) vs SVH (K=1) per mode on clean queries (excluding queries that timed out!)
    md += [
        "",
        "## 2. MVH (`K>1`) vs. SVH (`K=1`) Self-Comparison (No-Timeout Queries Only)",
        "| Solver | Instances (No T/O) | MVH Beats SVH | Win Rate | Median Best Speedup vs K=1 | Median Expansion Drop at Max K |",
        "| :--- | :---: | :---: | :---: | :---: | :---: |",
    ]
    for mode in LOO_MODES:
        inst, wins = 0, 0
        spds, ereds = [], []
        for q in all_q:
            qk = q + (mode,)
            if qk in had_to or qk not in by_q_mode:
                continue
            lst = sorted(by_q_mode[qk], key=lambda r: eff_k(int(r["k_cap"])))
            r1 = next((r for r in lst if int(r["k_cap"]) == 1), None)
            others = [r for r in lst if int(r["k_cap"]) != 1]
            if not r1 or not others:
                continue
            inst += 1
            t1 = float(r1["time_ms"])
            tb = min(float(r["time_ms"]) for r in others)
            if tb < t1:
                wins += 1
            spds.append(t1 / tb if tb > 0 else 1.0)
            e1 = float(r1["expansions"])
            em = float(lst[-1]["expansions"])
            if e1 > 0:
                ereds.append(100.0 * (1.0 - em / e1))
        wr = 100.0 * wins / inst if inst else 0.0
        md.append(f"| {labels[mode]} | {inst} | {wins}/{inst} | **{wr:.1f}%** | {np.median(spds):.2f}x | **-{np.median(ereds):.1f}%** |")

    # FAST3 vs FAST3_WIT summary from study_csv
    if os.path.exists(study_csv):
        with open(study_csv, "r", encoding="utf-8") as f:
            srows = list(csv.DictReader(f))
        smap = defaultdict(dict)
        smis = 0
        for r in srows:
            if r["bit_status"] == "MISMATCH":
                smis += 1
            if r["timeout"] == "0":
                smap[(r["map_id"], r["M"], r["start"], r["goal"], int(r["k_cap"]))][r["solver"]] = r
        wit_spds_all, wit_spds_big, wit_cmp_reds = [], [], []
        for (mid, M, s, g, kc), sd in smap.items():
            if "FAST3" in sd and "FAST3_WIT" in sd:
                t_base = float(sd["FAST3"]["search_time_ms"])
                t_wit = float(sd["FAST3_WIT"]["search_time_ms"])
                c_base = float(sd["FAST3"]["cmp_chooseh"])
                c_wit = float(sd["FAST3_WIT"]["cmp_chooseh"])
                if t_wit > 0:
                    wit_spds_all.append(t_base / t_wit)
                    if kc == 0 or kc >= 32:
                        wit_spds_big.append(t_base / t_wit)
                if c_wit > 0 and (kc == 0 or kc >= 32):
                    wit_cmp_reds.append(c_base / c_wit)
        md += [
            "",
            "## 3. Rebuilt `FAST3_WIT` vs. `FAST3` (`mvh_study_runner.exe`)",
            f"- Rows: `{len(srows)}` | Mismatches: `{smis}`",
            f"- Median speedup (all `K`): **{np.median(wit_spds_all):.2f}x** ({len(wit_spds_all)} pairs)" if wit_spds_all else "- No all-K pairs",
            f"- Median speedup (`K >= 32` or `max`): **{np.median(wit_spds_big):.2f}x** (max **{np.max(wit_spds_big):.2f}x**, median `cmp_chooseh` reduction **{np.median(wit_cmp_reds):.2f}x**)" if wit_spds_big else "- No big-K pairs",
        ]

    md_path = os.path.join(out_dir, "real_domains_k_curve_v2_summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print(f"[DONE] Summary: {md_path}", flush=True)
    print(f"[DONE] Plots:   {plot_rt}, {plot_exp}", flush=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cutoff", type=int, default=20)
    args = ap.parse_args()

    prevent_sleep()
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.join(REPO, "benchmarks", "runs", f"{ts}_real_domains_k_curve_v2")
    os.makedirs(out_dir, exist_ok=True)
    mvh_root = os.path.join(out_dir, "mvh_cache")
    sol_root = os.path.join(out_dir, "sol_tmp")
    os.makedirs(sol_root, exist_ok=True)

    with open(os.path.join(out_dir, "run_meta.json"), "w", encoding="utf-8") as f:
        json.dump({"git_hash": get_git_hash(), "cli_args": sys.argv[1:], "targets": TARGETS, "k_caps": K_CAPS}, f, indent=2)

    lookup = load_manifest_lookup()
    raw_csv = os.path.join(out_dir, "real_domains_k_curve_v2_raw.csv")
    study_csv = os.path.join(out_dir, "fast3_vs_wit_study.csv")

    fields = [
        "domain", "map_id", "M", "query_id", "start", "goal", "k_cap",
        "mode", "time_ms", "expansions", "generations", "cmpchk", "cmpupd",
        "pareto_size", "sha256", "timeout", "bit_status",
    ]
    study_fields = None
    study_rows_all = []

    print(f"[START v2] out_dir={out_dir} targets={len(TARGETS)}", flush=True)
    with open(raw_csv, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        w.writeheader()

        for map_id, M, max_q, eps in TARGETS:
            if map_id not in lookup:
                print(f"[SKIP] {map_id}", flush=True)
                continue
            entry = lookup[map_id]
            queries = load_queries_list(entry["queries"], max_q)
            for qid, start, goal, _ in queries:
                dump_dir = os.path.join(mvh_root, f"{map_id}_M{M}_{qid}")
                srows = dump_and_run_study(entry, M, qid, start, goal, eps, dump_dir, args.cutoff)
                if srows:
                    if study_fields is None:
                        study_fields = list(srows[0].keys())
                    study_rows_all.extend(srows)

                for k in K_CAPS:
                    mvh_file = os.path.join(dump_dir, f"{map_id}_M{M}_q1_apex_K{k}.mvh")
                    if not os.path.exists(mvh_file):
                        continue
                    oracle_sha = None
                    for mode in LOO_MODES:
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
            print(f"[OK] {entry['domain']} / {map_id} M={M}", flush=True)

    if study_fields and study_rows_all:
        with open(study_csv, "w", newline="", encoding="utf-8") as sf:
            sw = csv.DictWriter(sf, fieldnames=study_fields)
            sw.writeheader()
            sw.writerows(study_rows_all)

    generate_plots_and_summary(raw_csv, study_csv, out_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

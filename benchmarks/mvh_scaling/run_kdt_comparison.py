#!/usr/bin/env python3
"""
Multi-Playground Fast Mechanism & K-d Tree Comparison Benchmark.

Exports exact capped .mvh files via mvh_study_runner.exe (--dump-mvh-dir) across
M = 3..6 playgrounds (Grids, MovingAI, Networks, US_Roads, Robotics) for both
APEX and DH heuristics (K = 1, 16, max), then benchmarks head-to-head on
identical graphs and .mvh files via leave_one_out_runner.exe:
  - ORACLE_BASELINE    : Maya Wohlf's original L-NAMOA*dr-MVH (linear scan)
  - MAYA_BASELINE      : Flat OPEN + linear frontiers (0 K-d trees)
  - ONLY_GOAL_KDT      : + Goal Frontier (T) K-d tree
  - KDT_GOAL_LOCAL     : + Local Frontier F(s) K-d tree
  - FAST_MVH_FULL      : Full Fast Mechanism (3 KDTs + Residue + Witness + Cache)
  - FAST_MVH_WITH_HKDT : + Heuristic K-d Tree (HKDT on H(s))

Verifies bit-identical Pareto fronts (sorted canonical SHA-256) and emits
deterministic artifacts under benchmarks/runs/<YYYY-MM-DD_HHMMSS>_kdt_comparison/.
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
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
STUDY_RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
LOO_RUNNER = os.path.join(REPO, "build", "Release", "leave_one_out_runner.exe")
MANIFEST = os.path.join(REPO, "benchmarks", "instances", "mvh_survey", "manifest.json")
SUMMARIZER = os.path.join(os.path.dirname(__file__), "summarize_kdt_comparison.py")

CREATE_NO_WINDOW = 0x08000000
HIGH_PRIORITY_CLASS = 0x00000080
FLAGS = (CREATE_NO_WINDOW | HIGH_PRIORITY_CLASS) if os.name == "nt" else 0

MODES = [
    "FAST_MVH_FULL",
    "FAST_MVH_WITH_HKDT",
    "KDT_GOAL_LOCAL",
    "ONLY_GOAL_KDT",
    "MAYA_BASELINE",
    "ORACLE_BASELINE",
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
    return {x["id"]: x for v in man.values() if isinstance(v, list) for x in v}


def load_queries_map(qfile: str) -> dict:
    out = {}
    with open(qfile, "r", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["query_id"]] = (int(r["start"]), int(r["goal"]), r.get("tier", ""))
    return out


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


def parse_mvh_stats(mvh_path: str) -> tuple[int, float]:
    counts = {}
    with open(mvh_path, "r", encoding="utf-8") as f:
        for ln in f:
            s = ln.strip()
            if not s:
                continue
            sid = s.split(None, 1)[0]
            counts[sid] = counts.get(sid, 0) + 1
    if not counts:
        return 0, 0.0
    max_k = max(counts.values())
    avg_k = sum(counts.values()) / len(counts)
    return max_k, avg_k


def parse_kv_line(stdout_txt: str) -> dict:
    for ln in reversed(stdout_txt.splitlines()):
        if "num_expansion=" in ln:
            return dict(KV_RE.findall(ln))
    return {}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--cutoff", type=int, default=60)
    ap.add_argument("--resume", action="store_true")
    ap.add_argument("--smoke", action="store_true")
    args = ap.parse_args()

    prevent_sleep()
    by_id = load_manifest_lookup()

    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    suffix = "_smoke" if args.smoke else ""
    out_dir = args.out_dir or os.path.join(REPO, "benchmarks", "runs", f"{ts}_kdt_comparison{suffix}")
    mvh_dir = os.path.join(REPO, "scratchpad", "kdt_comp_mvh")
    sol_tmp = os.path.join(REPO, "scratchpad", "kdt_comp_sol.txt")
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(mvh_dir, exist_ok=True)

    raw_csv = os.path.join(out_dir, "kdt_comparison_raw.csv")
    log_path = os.path.join(out_dir, "campaign.log")

    # Representative multi-playground suite spanning M=3..6 and all domains
    suite = [
        # M=3
        ("Grids", "grid_25x25_M3_rho-0.6", 3, ["diag_full", "anti_diag"], ["apex", "dh"], [1, 16, 0]),
        ("MovingAI", "MAI_dao_arena", 3, ["medium_2", "long_3"], ["apex", "dh"], [16, 0]),
        ("Networks", "RGG_n2000", 3, ["long_3"], ["apex", "dh"], [16, 0]),
        ("US_Roads", "US_BAY_sub5k", 3, ["long_5"], ["apex", "dh"], [16, 0]),
        # M=4
        ("Grids", "grid_16x16_M4_rho-0.6", 4, ["diag_full", "anti_diag"], ["apex", "dh"], [1, 16, 0]),
        ("MovingAI", "MAI_dao_arena", 4, ["medium_2"], ["apex", "dh"], [16, 0]),
        ("Networks", "RGG_n120", 4, ["medium_2"], ["apex", "dh"], [0]),
        ("US_Roads", "US_ChicagoSketch", 4, ["long_5"], ["apex", "dh"], [0]),
        # M=5
        ("Grids", "grid_10x10_M5_rho-0.6", 5, ["anti_diag", "diag_full"], ["apex", "dh"], [1, 16, 0]),
        ("Networks", "RGG_n120", 5, ["medium_2"], ["apex", "dh"], [0]),
        ("US_Roads", "US_ChicagoSketch", 5, ["long_5"], ["apex", "dh"], [0]),
        # M=6
        ("Grids", "grid_10x10_M6_rho-0.6", 6, ["anti_diag", "diag_full"], ["apex", "dh"], [1, 16, 0]),
        ("Grids", "grid_8x8_M6_rho-0.6", 6, ["anti_diag"], ["apex", "dh"], [0]),
        ("Robotics", "Panda_8DOF_RRG", 6, ["0001", "0005"], ["apex", "dh"], [0]),
        ("Networks", "RGG_n120", 6, ["medium_2"], ["apex", "dh"], [0]),
    ]

    if args.smoke:
        suite = [
            ("Grids", "grid_16x16_M4_rho-0.6", 4, ["diag_full"], ["apex"], [16, 0]),
        ]

    with open(os.path.join(out_dir, "run_info.json"), "w", encoding="utf-8") as f:
        json.dump({
            "timestamp": ts,
            "git_commit": get_git_hash(),
            "cutoff_s": args.cutoff,
            "modes": MODES,
            "suite": [{"domain": d, "map_id": m, "M": M, "queries": qs, "heuristics": hs, "k": ks} for d, m, M, qs, hs, ks in suite],
        }, f, indent=2)

    fields = [
        "domain", "map_id", "M", "query_id", "start", "goal", "heuristic_family",
        "k_cap", "max_k_actual", "avg_k_graph", "mode", "num_solutions",
        "num_expansion", "num_generation", "num_reinsertion", "runtime_ms",
        "us_per_node", "timeout", "cmpchk", "cmpupd", "cmp_chooseh", "cmp_full",
        "total_dom_checks", "num_full_dom", "num_good_fb", "num_bad_fb",
        "num_fb_indexed", "num_local_trees", "goal_is_tree", "num_htree_nodes",
        "sol_sha256", "bit_status",
    ]
    done_queries = set()
    if args.resume and os.path.exists(raw_csv) and os.path.getsize(raw_csv) > 0:
        with open(raw_csv, "r", encoding="utf-8") as rf:
            for r in csv.DictReader(rf):
                done_queries.add((r["map_id"], int(r["M"]), r["query_id"]))

    need_hdr = not os.path.exists(raw_csv) or os.path.getsize(raw_csv) == 0
    csvf = open(raw_csv, "a", newline="", encoding="utf-8")
    writer = csv.DictWriter(csvf, fieldnames=fields)
    if need_hdr:
        writer.writeheader()
        csvf.flush()

    logf = open(log_path, "a", encoding="utf-8")
    total_runs = 0
    mismatches = 0

    for dom, mid, M, qids, hfs, krungs in suite:
        e = by_id[mid]
        qmap = load_queries_map(e["queries"])
        objs = [str(i) for i in range(M)]
        kladder_str = ",".join(str(k) for k in krungs)
        stage_csv = os.path.join(mvh_dir, "dump_stage.csv")

        for qid in qids:
            if qid not in qmap or (mid, M, qid) in done_queries:
                continue
            s, g, _ = qmap[qid]

            # Step 1: Dump .mvh files via mvh_study_runner
            dump_cmd = [
                STUDY_RUNNER,
                "--map", e["dir"],
                "--map-id", mid,
                "--domain", dom,
                "--graph-mode", "directed",
                "--start", str(s),
                "--goal", str(g),
                "--heuristics", ",".join(hfs),
                "--solvers", "FAST3",
                "--k-ladder", kladder_str,
                "--apex-eps", "0.0,0.02,0.05",
                "--dh-landmark-mode", "mo_fps",
                "--dh-landmarks", "16",
                "--dh-active", "6",
                "--dh-eps", "0.02",
                "--dh-max-reps", "0",
                "--timeout", str(max(args.cutoff, 60)),
                "--build-timeout", "180",
                "--dump-mvh-dir", mvh_dir,
                "--out-csv", stage_csv,
                "--objectives", *objs,
            ]
            try:
                dp = subprocess.run(dump_cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=600)
                if dp.returncode != 0:
                    msg = f"[DUMP FAIL] {mid} M={M} q={qid} rc={dp.returncode} err={dp.stderr.strip()[:120]}"
                    print(msg, flush=True)
                    logf.write(msg + "\n")
                    logf.flush()
                    continue
            except subprocess.TimeoutExpired:
                msg = f"[DUMP TIMEOUT] {mid} M={M} q={qid}"
                print(msg, flush=True)
                logf.write(msg + "\n")
                logf.flush()
                continue

            # Step 2: Benchmark all 6 solver architectures on each exported .mvh
            for hf in hfs:
                for kc in krungs:
                    mvh_file = os.path.join(mvh_dir, f"{mid}_M{M}_q1_{hf}_K{kc}.mvh")
                    if not os.path.exists(mvh_file):
                        # Lower rungs already saturated or skipped (e.g. K=0 skipped if K=16 >= max_k)
                        continue
                    max_k_actual, avg_k_graph = parse_mvh_stats(mvh_file)

                    oracle_sha = None
                    mode_times = {}
                    for mode in MODES:
                        if os.path.exists(sol_tmp):
                            os.remove(sol_tmp)
                        cmd = [
                            LOO_RUNNER,
                            "--map", e["dir"],
                            "--objectives", *objs,
                            "--start", str(s),
                            "--goal", str(g),
                            "--mvh", mvh_file,
                            "--mode", mode,
                            "--cutoffTime", str(args.cutoff),
                            "--sol-out", sol_tmp,
                        ]
                        try:
                            p = subprocess.run(cmd, capture_output=True, text=True, creationflags=FLAGS, timeout=args.cutoff + 30)
                            kv = parse_kv_line(p.stdout)
                            to = int(kv.get("time_limit_reached", "1" if p.returncode != 0 else "0"))
                        except subprocess.TimeoutExpired:
                            kv = {}
                            to = 1

                        if to == 0 and kv and os.path.exists(sol_tmp):
                            sha, sol_cnt = canonical_sol_sha256(sol_tmp)
                            if oracle_sha is None:
                                oracle_sha = sha
                                bstat = "BIT-OK"
                            elif sha == oracle_sha:
                                bstat = "BIT-OK"
                            else:
                                bstat = "MISMATCH"
                                mismatches += 1
                        else:
                            sha = "TIMEOUT"
                            bstat = "TIMEOUT"

                        exp = int(kv.get("num_expansion", "0"))
                        rt_ms = float(kv.get("runtime_s", str(args.cutoff))) * 1000.0
                        us_node = (rt_ms * 1000.0 / exp) if exp > 0 else 0.0
                        cmpchk = int(kv.get("cmpchk", "0"))
                        cmp_ch = int(kv.get("cmp_chooseh", "0"))
                        cmp_fl = int(kv.get("cmp_full", "0"))
                        tot_dom = cmpchk + cmp_ch + cmp_fl

                        writer.writerow({
                            "domain": dom, "map_id": mid, "M": M, "query_id": qid,
                            "start": s, "goal": g, "heuristic_family": hf,
                            "k_cap": kc, "max_k_actual": max_k_actual, "avg_k_graph": f"{avg_k_graph:.3f}",
                            "mode": mode, "num_solutions": kv.get("num_solutions", "0"),
                            "num_expansion": exp, "num_generation": kv.get("num_generation", "0"),
                            "num_reinsertion": kv.get("num_reinsertion", "0"),
                            "runtime_ms": f"{rt_ms:.4f}", "us_per_node": f"{us_node:.4f}",
                            "timeout": to, "cmpchk": cmpchk, "cmpupd": kv.get("cmpupd", "0"),
                            "cmp_chooseh": cmp_ch, "cmp_full": cmp_fl,
                            "total_dom_checks": tot_dom,
                            "num_full_dom": kv.get("num_full_dominance_check", "0"),
                            "num_good_fb": kv.get("num_good_fallback", "0"),
                            "num_bad_fb": kv.get("num_bad_fallback", "0"),
                            "num_fb_indexed": kv.get("num_fallback_indexed", "0"),
                            "num_local_trees": kv.get("num_local_trees", "0"),
                            "goal_is_tree": kv.get("goal_is_tree", "0"),
                            "num_htree_nodes": kv.get("num_htree_nodes", "0"),
                            "sol_sha256": sha, "bit_status": bstat,
                        })
                        csvf.flush()
                        mode_times[mode] = (rt_ms, to, bstat)
                        total_runs += 1

                    f_ms = mode_times.get("FAST_MVH_FULL", (0.0, 1, ""))[0]
                    o_ms, o_to, _ = mode_times.get("ORACLE_BASELINE", (0.0, 1, ""))
                    m_ms, m_to, _ = mode_times.get("MAYA_BASELINE", (0.0, 1, ""))
                    sp_o = (o_ms / f_ms) if (f_ms > 0 and not o_to) else 0.0
                    sp_m = (m_ms / f_ms) if (f_ms > 0 and not m_to) else 0.0
                    line = (
                        f"[KDT] {dom} {mid} M={M} q={qid} {hf} K={kc}(max={max_k_actual}) | "
                        f"FAST={f_ms:.1f}ms | MAYA_FLAT={m_ms:.1f}ms({sp_m:.2f}x) | "
                        f"ORACLE={o_ms:.1f}ms({sp_o:.2f}x{' TO' if o_to else ''}) | mismatches={mismatches}"
                    )
                    print(line, flush=True)
                    logf.write(line + "\n")
                    logf.flush()

                    # Clean up the temporary .mvh once all 6 modes ran so scratchpad stays tidy
                    try:
                        os.remove(mvh_file)
                    except OSError:
                        pass

    csvf.close()
    logf.close()
    if os.path.exists(sol_tmp):
        try:
            os.remove(sol_tmp)
        except OSError:
            pass

    print(f"[KDT SUITE DONE] dir={out_dir} runs={total_runs} mismatches={mismatches}", flush=True)
    if os.path.exists(SUMMARIZER):
        subprocess.run([sys.executable, SUMMARIZER, "--raw-csv", raw_csv, "--out-dir", out_dir], check=False)
    return 1 if mismatches > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())

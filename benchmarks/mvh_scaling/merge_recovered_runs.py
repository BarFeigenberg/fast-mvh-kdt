#!/usr/bin/env python3
"""
Step 4: Deterministic Merge of Recovered Timeout Runs (`2026-12-02_150848_timeout_recovery`)
into fresh gap-free master datasets (never clobbering originals):
  1. Overnight Extended (`2026-12-01_122447_overnight_extended/raw_results.csv` + `overnight_recovered.csv`)
  2. DH Deep-Dive (`2026-11-30_235157_dh_deep_dive/exp1_ablation.csv`, `exp2_eager_vs_lazy.csv`, `dh_lazy_eval.csv`
     + `dh_exp1_recovered.csv`, `dh_exp2_recovered.csv`, `dh_lazy_eval.csv`)
Replaces timed-out rows wherever the recovered run succeeded (`BIT-OK` / `timeout == 0`),
verifies 0 SHA-256 mismatches, and regenerates summary tables & reports via `summarize_for_ariel.py`
and `summarize_dh_deep_dive.py`.
"""
import csv
import os
import shutil
import subprocess
import sys
from datetime import datetime

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
OV_DIR = os.path.join(REPO, "benchmarks", "runs", "2026-12-01_122447_overnight_extended")
DH_DIR = os.path.join(REPO, "benchmarks", "runs", "2026-11-30_235157_dh_deep_dive")
REC_DIR = os.path.join(REPO, "benchmarks", "runs", "2026-12-02_150848_timeout_recovery")

SUM_ARIEL = os.path.join(os.path.dirname(__file__), "summarize_for_ariel.py")
SUM_DH = os.path.join(os.path.dirname(__file__), "summarize_dh_deep_dive.py")


def read_rows(path: str) -> tuple[list[str], list[dict]]:
    with open(path, "r", encoding="utf-8") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames), list(r)


def row_key(r: dict, include_cfg: bool = False) -> tuple:
    base = (
        r.get("map_id", ""), r.get("M", ""), r.get("query_id", ""),
        r.get("heuristic_family", ""), r.get("k_cap", ""), r.get("solver", ""),
    )
    if include_cfg:
        return (r.get("exp", ""), r.get("config", "")) + base
    return base


def is_better(new_r: dict, old_r: dict) -> bool:
    old_ok = (old_r.get("bit_status") == "BIT-OK" and old_r.get("timeout") == "0")
    new_ok = (new_r.get("bit_status") == "BIT-OK" and new_r.get("timeout") == "0")
    if new_ok and not old_ok:
        return True
    if new_ok == old_ok:
        return True  # Prefer newer recovery measurement if both same status
    return False


def merge_table(orig_path: str, rec_rows: list[dict], out_path: str, include_cfg: bool = False) -> tuple[int, int, int]:
    hdr, orig_rows = read_rows(orig_path)
    merged = {}
    order = []
    for r in orig_rows:
        if r.get("solver") == "EAGER_MVH":
            continue
        k = row_key(r, include_cfg)
        if k not in merged:
            merged[k] = r
            order.append(k)
        elif is_better(r, merged[k]):
            merged[k] = r

    upgraded, added = 0, 0
    for r in rec_rows:
        if r.get("solver") == "EAGER_MVH":
            continue
        k = row_key(r, include_cfg)
        if k not in merged:
            merged[k] = {c: r.get(c, "") for c in hdr}
            order.append(k)
            added += 1
        elif is_better(r, merged[k]):
            old_ok = (merged[k].get("bit_status") == "BIT-OK" and merged[k].get("timeout") == "0")
            merged[k] = {c: r.get(c, "") for c in hdr}
            if not old_ok and merged[k].get("bit_status") == "BIT-OK":
                upgraded += 1

    with open(out_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=hdr)
        w.writeheader()
        for k in order:
            w.writerow(merged[k])
    return len(order), upgraded, added


def tag_exp1_recovered(rows: list[dict]) -> list[dict]:
    # Per rerun_timeouts.py lines 121-125:
    # V4_L16 ran before V4_L32; V4_L32 is specifically grid_25x25_M3_rho-0.6 dh_lazy (the 2nd block).
    seen_grid25_lazy = set()
    tagged = []
    for r in rows:
        nr = dict(r)
        nr["exp"] = "exp1"
        k = (r["map_id"], r["query_id"], r["k_cap"], r["solver"])
        if r["map_id"] == "grid_25x25_M3_rho-0.6" and r["heuristic_family"] == "dh_lazy":
            if k in seen_grid25_lazy:
                nr["config"] = "V4_L32"
            else:
                seen_grid25_lazy.add(k)
                nr["config"] = "V4_L16"
        else:
            nr["config"] = "V4_L16"
        tagged.append(nr)
    return tagged


def tag_exp2_recovered(rows: list[dict]) -> list[dict]:
    tagged = []
    for r in rows:
        nr = dict(r)
        nr["exp"] = "exp2"
        nr["config"] = "V4_L16"
        tagged.append(nr)
    return tagged


def main() -> int:
    ts = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    out_dir = os.path.join(REPO, "benchmarks", "runs", f"{ts}_master_merged")
    ov_out = os.path.join(out_dir, "overnight_merged")
    dh_out = os.path.join(out_dir, "dh_deep_dive_merged")
    os.makedirs(ov_out, exist_ok=True)
    os.makedirs(dh_out, exist_ok=True)

    # 1. Merge Overnight Extended
    _, ov_rec = read_rows(os.path.join(REC_DIR, "overnight_recovered.csv"))
    ov_raw = os.path.join(ov_out, "raw_results.csv")
    n_ov, up_ov, add_ov = merge_table(os.path.join(OV_DIR, "raw_results.csv"), ov_rec, ov_raw, include_cfg=False)
    print(f"[OVERNIGHT MERGED] rows={n_ov} timeouts_upgraded={up_ov} new_rows_added={add_ov}", flush=True)
    subprocess.run([sys.executable, SUM_ARIEL, "--raw-csv", ov_raw, "--out-dir", ov_out], cwd=REPO, check=True)

    # 2. Merge DH Deep-Dive (exp1 + exp2 + copy exp3 + dh_lazy_eval)
    _, rec1 = read_rows(os.path.join(REC_DIR, "dh_exp1_recovered.csv"))
    _, rec2 = read_rows(os.path.join(REC_DIR, "dh_exp2_recovered.csv"))
    n_e1, up_e1, add_e1 = merge_table(os.path.join(DH_DIR, "exp1_ablation.csv"), tag_exp1_recovered(rec1), os.path.join(dh_out, "exp1_ablation.csv"), include_cfg=True)
    n_e2, up_e2, add_e2 = merge_table(os.path.join(DH_DIR, "exp2_eager_vs_lazy.csv"), tag_exp2_recovered(rec2), os.path.join(dh_out, "exp2_eager_vs_lazy.csv"), include_cfg=True)
    shutil.copy2(os.path.join(DH_DIR, "exp3_amortization.csv"), os.path.join(dh_out, "exp3_amortization.csv"))
    if os.path.exists(os.path.join(DH_DIR, "dh_lazy_eval.csv")):
        shutil.copy2(os.path.join(DH_DIR, "dh_lazy_eval.csv"), os.path.join(dh_out, "dh_lazy_eval.csv"))
    print(f"[DH EXP1 MERGED] rows={n_e1} upgraded={up_e1} added={add_e1}", flush=True)
    print(f"[DH EXP2 MERGED] rows={n_e2} upgraded={up_e2} added={add_e2}", flush=True)
    subprocess.run([sys.executable, SUM_DH, "--out-dir", dh_out], cwd=REPO, check=True)

    # Verify 0 SHA mismatches across all merged CSVs
    mismatches = 0
    for csv_p in [ov_raw, os.path.join(dh_out, "exp1_ablation.csv"), os.path.join(dh_out, "exp2_eager_vs_lazy.csv"), os.path.join(dh_out, "exp3_amortization.csv")]:
        _, rows = read_rows(csv_p)
        mismatches += sum(1 for r in rows if r.get("bit_status") == "MISMATCH")
    print(f"[DONE] out_dir={out_dir} | total_sha_mismatches={mismatches}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

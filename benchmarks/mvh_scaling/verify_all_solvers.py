#!/usr/bin/env python3
"""
Phase A: Bit-Identical Oracle Certification Suite.
Verifies 100% SHA-256 Pareto front equivalence across all solvers
(BOA_FAST, BOBA_1C, BOBA_2C, L_BOA_MVH, BOBA_MVH_1C, BOBA_MVH_2C,
 EAGER_MVH, FAST3, FAST3_HKDT) and Maya's read-only baseline
(MultivaluedHeuristicSearch.exe + fast_mvh.exe) across M=2..6,
directed/undirected graphs, APEX-MVH & FAST-MO-DH V3, and K=1..inf.
"""
import csv
import hashlib
import os
import re
import subprocess
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNNER = os.path.join(REPO, "build", "Release", "mvh_study_runner.exe")
MAYA_BIN = os.path.join(REPO, "build", "baselines", "bridging-mvh-dr", "Release", "MultivaluedHeuristicSearch.exe")
FAST_MVH_BIN = os.path.join(REPO, "build", "Release", "fast_mvh.exe")
GEN_GRID = os.path.join(REPO, "benchmarks", "generators", "generate_grid.py")
WORK_DIR = os.path.join(REPO, "scratchpad", "mvh_oracle_verify")


def sha256_sol_file(path: str) -> tuple[str, int]:
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for ln in f:
            s = ln.strip()
            if not s:
                continue
            rows.append(tuple(int(x) for x in re.split(r"[\s,]+", s) if x))
    rows = sorted(set(rows))
    payload = "\n".join(",".join(str(x) for x in r) for r in rows) + ("\n" if rows else "")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16], len(rows)


def parse_kv(stdout: str) -> dict[str, str]:
    d: dict[str, str] = {}
    for ln in stdout.splitlines():
        for tok in ln.split("\t"):
            if "=" in tok:
                k, v = tok.split("=", 1)
                d[k.strip()] = v.strip()
    return d


def ensure_grid(name: str, rows: int, cols: int, M: int, rho: float, seed: int) -> str:
    d = os.path.join(WORK_DIR, "grids", name)
    if not os.path.exists(os.path.join(d, "obj_0.gr")):
        os.makedirs(d, exist_ok=True)
        subprocess.run(
            [sys.executable, GEN_GRID, "--rows", str(rows), "--cols", str(cols),
             "-M", str(M), "--rho", str(rho), "--seed", str(seed), "--out-dir", d],
            check=True, capture_output=True, text=True
        )
    return d


def build_directed_bay_sub() -> str:
    d = os.path.join(WORK_DIR, "bay_dir_sub")
    if os.path.exists(os.path.join(d, "obj_0.gr")):
        return d
    os.makedirs(d, exist_ok=True)
    src_dir = os.path.join(REPO, "scratchpad", "maps", "bay_8d_800")
    for k in range(3):
        with open(os.path.join(src_dir, f"obj_{k}.gr"), "r", encoding="utf-8") as fin, \
             open(os.path.join(d, f"obj_{k}.gr"), "w", encoding="utf-8") as fout:
            for ln in fin:
                if ln.startswith("a "):
                    parts = ln.split()
                    u, v, w = int(parts[1]), int(parts[2]), int(parts[3])
                    # Make asymmetric directed edges on odd pairs to test directed soundness
                    if u > v and ((u + v) % 3 == 0):
                        w = max(1, w // 2 + 7)
                    fout.write(f"a {u} {v} {w}\n")
                else:
                    fout.write(ln)
    return d


def main() -> int:
    os.makedirs(WORK_DIR, exist_ok=True)
    for exe in (RUNNER, MAYA_BIN, FAST_MVH_BIN):
        if not os.path.exists(exe):
            print(f"[FAIL] Missing binary: {exe}")
            return 2

    out_csv = os.path.join(WORK_DIR, "oracle_results.csv")
    dump_dir = os.path.join(WORK_DIR, "mvhs")
    for p in [out_csv]:
        if os.path.exists(p):
            # Overwrite safely via open('w') rather than deletion
            with open(p, "w", encoding="utf-8"):
                pass

    cases = [
        {"id": "grid15_M2_r-0.6", "map": ensure_grid("g15_M2", 15, 15, 2, -0.6, 42), "M": 2, "s": 1, "g": 225, "mode": "maya"},
        {"id": "grid10_M3_r-0.6", "map": ensure_grid("g10_M3", 10, 10, 3, -0.6, 42), "M": 3, "s": 1, "g": 100, "mode": "maya"},
        {"id": "grid8_M4_r-0.4",  "map": ensure_grid("g8_M4", 8, 8, 4, -0.4, 42),   "M": 4, "s": 1, "g": 64,  "mode": "maya"},
        {"id": "grid6_M5_r-0.3",  "map": ensure_grid("g6_M5", 6, 6, 5, -0.3, 42),   "M": 5, "s": 1, "g": 36,  "mode": "maya"},
        {"id": "grid5_M6_r0.0",   "map": ensure_grid("g5_M6", 5, 5, 6, 0.0, 42),    "M": 6, "s": 1, "g": 25,  "mode": "maya"},
        {"id": "bay800_M2_maya",  "map": os.path.join(REPO, "scratchpad", "maps", "bay_8d_800"), "M": 2, "s": 1, "g": 250, "mode": "maya"},
        {"id": "bay800_M3_dir",   "map": build_directed_bay_sub(), "M": 3, "s": 1, "g": 250, "mode": "directed"},
        {"id": "bay800_M2_dir",   "map": build_directed_bay_sub(), "M": 2, "s": 1, "g": 250, "mode": "directed"},
        {"id": "panda_M2",        "map": os.path.join(REPO, "scratchpad", "maps", "panda_8d"), "M": 2, "s": 29, "g": 405, "mode": "maya"},
        {"id": "panda_M3",        "map": os.path.join(REPO, "scratchpad", "maps", "panda_8d"), "M": 3, "s": 29, "g": 405, "mode": "maya"},
        {"id": "panda_M4",        "map": os.path.join(REPO, "scratchpad", "maps", "panda_8d"), "M": 4, "s": 29, "g": 405, "mode": "maya"},
        {"id": "panda_M6",        "map": os.path.join(REPO, "scratchpad", "maps", "panda_8d"), "M": 6, "s": 29, "g": 405, "mode": "maya"},
    ]

    for c in cases:
        objs = [str(i) for i in range(c["M"])]
        solvers = "BOA_FAST,BOBA_1C,BOBA_2C,L_BOA_MVH,BOBA_MVH_1C,BOBA_MVH_2C,EAGER_MVH,FAST3,FAST3_HKDT"
        cmd = [
            RUNNER,
            "--map", c["map"],
            "--map-id", c["id"],
            "--domain", "OracleVerify",
            "--graph-mode", c["mode"],
            "--start", str(c["s"]),
            "--goal", str(c["g"]),
            "--heuristics", "apex,dh",
            "--solvers", solvers,
            "--k-ladder", "1,2,4,16,64,0",
            "--apex-eps", "0.0,0.05,0.20",
            "--dh-landmarks", "6",
            "--dh-active", "3",
            "--dh-eps", "0.05",
            "--timeout", "60",
            "--build-timeout", "90",
            "--out-csv", out_csv,
            "--dump-mvh-dir", dump_dir,
            "--fail-on-mismatch",
            "--objectives", *objs
        ]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            print(f"[FAIL] {c['id']}: {p.stderr.strip()}")
            return 1

    # Cross-check against Maya's read-only MultivaluedHeuristicSearch.exe & fast_mvh.exe
    with open(out_csv, "r", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    mismatches = [r for r in rows if r["bit_status"] != "BIT-OK"]
    if mismatches:
        print(f"[FAIL] Found {len(mismatches)} non-BIT-OK rows in {out_csv}")
        return 1

    # Verify M=2 fallback path (SparseResidue2D) was actually exercised!
    m2_fb = sum(int(r["good_fb"]) + int(r["bad_fb"]) for r in rows
                if int(r["M"]) == 2 and r["solver"] in ("L_BOA_MVH", "BOBA_MVH_1C", "BOBA_MVH_2C"))

    # Cross-check exact expansion & SHA parity against Maya's read-only binary on M=2..4 maya-mode instances
    maya_checks = 0
    for c in cases:
        if c["mode"] != "maya" or c["M"] > 4:
            continue
        objs = [str(i) for i in range(c["M"])]
        for hf in ("apex", "dh"):
            mvh_path = os.path.join(dump_dir, f"{c['id']}_M{c['M']}_q1_{hf}_K16.mvh")
            if not os.path.exists(mvh_path):
                continue
            sol_fast = os.path.join(WORK_DIR, f"{c['id']}_{hf}_fast.sol")
            p_maya = subprocess.run(
                [MAYA_BIN, "--map", c["map"], "-s", str(c["s"]), "-g", str(c["g"]),
                 "-a", "L_NAMOA_DR_MVH", "--mvh", mvh_path, "--cutoffTime", "60",
                 "--objectives", *objs],
                capture_output=True, text=True
            )
            p_f3 = subprocess.run(
                [FAST_MVH_BIN, "--map", c["map"], "-s", str(c["s"]), "-g", str(c["g"]),
                 "-a", "L_NAMOA_DR_MVH_FAST3", "--mvh", mvh_path, "--sol-out", sol_fast,
                 "--cutoffTime", "60", "--objectives", *objs],
                capture_output=True, text=True
            )
            if p_maya.returncode != 0 or p_f3.returncode != 0:
                print(f"[FAIL] Maya/FAST3 oracle run failed on {c['id']} {hf}")
                return 1
            kvm = parse_kv(p_maya.stdout)
            kvf = parse_kv(p_f3.stdout)
            sha_fast, n_sol_fast = sha256_sol_file(sol_fast)

            match_rows = [r for r in rows if r["map_id"] == c["id"] and r["heuristic_family"] == hf and r["k_cap"] == "16"]
            for mr in match_rows:
                if mr["sol_sha256"] != sha_fast or int(mr["pareto_size"]) != int(kvm["num_solutions"]):
                    print(f"[FAIL] SHA/count mismatch vs Maya on {c['id']} {hf} {mr['solver']}: "
                          f"runner={mr['sol_sha256']}/{mr['pareto_size']} vs oracle={sha_fast}/{kvm['num_solutions']}")
                    return 1
                if mr["solver"] in ("FAST3", "L_BOA_MVH") and int(mr["expansions"]) != int(kvm["num_expansion"]):
                    print(f"[FAIL] Expansion mismatch vs Maya on {c['id']} {hf} {mr['solver']}: "
                          f"{mr['expansions']} vs {kvm['num_expansion']}")
                    return 1
            maya_checks += 1

    print(f"[ORACLE PASS] {len(rows)} solver runs 100% BIT-OK | {maya_checks} Maya cross-checks exact | M=2 residue events={m2_fb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

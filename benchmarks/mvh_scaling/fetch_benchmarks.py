#!/usr/bin/env python3
"""
Download public external benchmarks and reference repositories for the MVH survey.
Supports --target (bay_local, us_tntp, repos, movingai, all) idempotently.
"""
import argparse
import json
import os
import shutil
import subprocess
import urllib.request

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXT = os.path.join(REPO, "benchmarks", "external")
DIMACS_DIR = os.path.join(EXT, "dimacs")
TNTP_DIR = os.path.join(EXT, "tntp")
MOVINGAI_DIR = os.path.join(EXT, "movingai")

US_TNTP_SPECS = [
    ("Anaheim", "Anaheim", "Anaheim_net.tntp"),
    ("Austin", "Austin", "Austin_net.tntp"),
    ("ChicagoSketch", "Chicago-Sketch", "ChicagoSketch_net.tntp"),
    ("EasternMass", "Eastern-Massachusetts", "EMA_net.tntp"),
    ("Philadelphia", "Philadelphia", "Philadelphia_net.tntp"),
    ("SiouxFalls", "SiouxFalls", "SiouxFalls_net.tntp"),
    ("ChicagoRegional", "chicago-regional", "ChicagoRegional_net.tntp"),
]


def run_curl(url: str, dst: str) -> bool:
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    p = subprocess.run(
        ["curl.exe", "--ssl-no-revoke", "--fail", "--location",
         "--connect-timeout", "15", "--max-time", "180", "--silent", "--show-error",
         "--output", dst, url],
        capture_output=True, text=True
    )
    if p.returncode != 0:
        print(f"[WARN] curl failed ({url}): {p.stderr.strip()}")
        return False
    return True


def run_git_clone(url: str, dst: str) -> bool:
    if os.path.exists(os.path.join(dst, ".git")):
        return True
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    p = subprocess.run(["git", "clone", "--depth", "1", url, dst], capture_output=True, text=True, env=env, timeout=120)
    if p.returncode != 0:
        print(f"[WARN] git clone failed ({url}): {p.stderr.strip()}")
        return False
    return True


def fetch_github_dir_tntp_fallback(folder: str, local_name: str) -> bool:
    dst = os.path.join(TNTP_DIR, f"{local_name}_net.tntp")
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        return True
    api = f"https://api.github.com/repos/bstabler/TransportationNetworks/contents/{folder}"
    try:
        req = urllib.request.Request(api, headers={"User-Agent": "mvh-study"})
        items = json.loads(urllib.request.urlopen(req, timeout=20).read())
        for x in items:
            if x["name"].lower().endswith("_net.tntp") and x.get("download_url"):
                return run_curl(x["download_url"], dst)
    except Exception as exc:
        print(f"[WARN] TNTP fallback failed for {folder}: {exc}")
    return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--target", choices=["bay_local", "us_tntp", "repos", "movingai", "all"], default="all")
    args = ap.parse_args()

    if args.target in ("bay_local", "all"):
        os.makedirs(DIMACS_DIR, exist_ok=True)
        bay_src = os.path.join(REPO, "FAST-MVH_Deliverables", "Road_Networks")
        copied = []
        for kind in ("d", "t"):
            local_gz = os.path.join(bay_src, f"BAY-{kind}.gr.gz")
            dst_gz = os.path.join(DIMACS_DIR, f"USA-road-{kind}.BAY.gr.gz")
            if os.path.exists(local_gz):
                if not os.path.exists(dst_gz):
                    shutil.copy2(local_gz, dst_gz)
                copied.append(kind)
        print(f"[BAY_LOCAL] ready={copied}")

    if args.target in ("us_tntp", "all"):
        os.makedirs(TNTP_DIR, exist_ok=True)
        got = []
        for local_name, folder, net_file in US_TNTP_SPECS:
            url = f"https://raw.githubusercontent.com/bstabler/TransportationNetworks/master/{folder}/{net_file}"
            dst = os.path.join(TNTP_DIR, f"{local_name}_net.tntp")
            if run_curl(url, dst) or fetch_github_dir_tntp_fallback(folder, local_name):
                got.append(local_name)
        print(f"[US_TNTP] ready={got}")

    if args.target in ("repos", "all"):
        repos = [
            ("https://bitbucket.org/s-ahmadi/biobj", os.path.join(EXT, "boba_ahmadi")),
        ]
        cloned = []
        for url, dst in repos:
            if run_git_clone(url, dst):
                cloned.append(os.path.basename(dst))
        print(f"[REPOS] cloned={cloned}")

    if args.target in ("movingai", "all"):
        os.makedirs(MOVINGAI_DIR, exist_ok=True)
        zips = [
            ("street", "https://movingai.com/benchmarks/street/street-map.zip"),
            ("dao", "https://movingai.com/benchmarks/dao/dao-map.zip"),
            ("maze", "https://movingai.com/benchmarks/maze/maze-map.zip"),
            ("room", "https://movingai.com/benchmarks/room/room-map.zip"),
            ("random", "https://movingai.com/benchmarks/random/random-map.zip"),
        ]
        got = []
        for name, url in zips:
            dst = os.path.join(MOVINGAI_DIR, f"{name}-map.zip")
            if run_curl(url, dst):
                got.append(name)
        print(f"[MOVINGAI] zips={got}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

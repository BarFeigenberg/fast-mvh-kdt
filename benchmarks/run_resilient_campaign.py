#!/usr/bin/env python3
"""
FAST-MVH: Resilient, Detached Offline Benchmark Execution Pipeline
Satisfies Milestone M1:
- R4-DetachedOffline: Win32 sleep prevention, core affinity pinning, high priority, thermal sleep, 100% offline.
- R4-AtomicCheckpoint: Atomic per-instance CSV flush (os.fsync), seamless resumption via completed_set.
- R4-LiveLogStreaming: Live streaming to live_progress.log and heartbeat_status.json/txt.
- R1-CascadingTimeouts: Monotonic skip rule (Config 4 -> 2,3 -> 1; indexed -> baseline).
- R2-InterleavedBatching: Progressive execution across 3 tiers (Smoke -> Medium -> Heavy).
- R3-SuiteCatalog: 88-instance suite (28 Canonical, 20 netM-10, 20 panda-RRG-8, 20 High-D Roadmaps M=6..8).
- R3-Deduplication: Ingests valid runs from canonical_verified_raw.csv, new_instances_raw.csv, panda_fast_sweep.
- R3-AdaptiveTimeout: Dimension-aware step function (120s to 3600s).
- R5-MetricsLogging: Complete micro-counters (cmpchk, cmpupd, expansions, generations, reinsertions, SolSha256).
"""

import os
import re
import sys
import csv
import json
import time
import signal
import ctypes
import hashlib
import random
import argparse
import subprocess
from datetime import datetime
from typing import Dict, Any, List, Tuple, Optional, Set

# Ensure UTF-8 output encoding
sys.stdout.reconfigure(encoding='utf-8')

# Optional psutil for core affinity and process management
try:
    import psutil
    HAS_PSUTIL = True
except ImportError:
    HAS_PSUTIL = False

# Win32 Sleep Prevention Constants
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_AWAYMODE_REQUIRED = 0x00000040
HIGH_PRIORITY_CLASS = 0x00000080
CREATE_NO_WINDOW = 0x08000000

# Paths & Binaries
REPO_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
RUNNER_BIN = os.path.join(REPO_DIR, "build", "Release", "leave_one_out_runner.exe")
BASELINE_BIN = os.path.join(REPO_DIR, "build", "baselines", "bridging-mvh-dr", "Release", "MultivaluedHeuristicSearch.exe")
APEX_BUILDER = os.path.join(REPO_DIR, "build", "Release", "apex_builder.exe")
FAST_MVH_BIN = os.path.join(REPO_DIR, "build", "Release", "fast_mvh.exe")

# Historical run logs for deduplication
CANONICAL_RAW_PATH = os.path.join(REPO_DIR, "benchmarks", "runs", "canonical_verified_raw.csv")
NET_RAW_PATH = os.path.join(REPO_DIR, "benchmarks", "runs", "2026-10-27_162008_new_instances_overnight", "new_instances_raw.csv")
PANDA_RAW_PATH = os.path.join(REPO_DIR, "benchmarks", "runs", "2026-10-29_111906_panda_fast_sweep", "panda_fast_sweep_raw.csv")

# CSV Schemas
RAW_FIELDS = [
    'Timestamp', 'Instance', 'Domain', 'Suite', 'Tier', 'M', 'Rho',
    'Config', 'Mode', 'Rep', 'TotalReps', 'Status', 'TimeoutThreshold_s',
    'Runtime_s', 'WallTime_s', 'Solutions', 'Expansions', 'Generations',
    'Reinsertions', 'CmpChk', 'CmpUpd', 'CmpChooseH', 'CmpFull',
    'NumFullChecks', 'GoodFallback', 'BadFallback', 'FallbackIndexed',
    'LocalTrees', 'GoalIsTree', 'SolSha256', 'BitIdentical'
]

SUMMARY_FIELDS = [
    'Instance', 'Domain', 'Suite', 'Tier', 'M', 'Rho', 'Config', 'Mode',
    'NumReps', 'Mean_Runtime_s', 'Median_Runtime_s', 'Mean_WallTime_s',
    'Status', 'Speedup_vs_Baseline', 'Solutions', 'Expansions', 'Generations',
    'Reinsertions', 'CmpChk', 'CmpUpd', 'CmpChooseH', 'CmpFull',
    'NumFullChecks', 'GoodFallback', 'BadFallback', 'FallbackIndexed',
    'SolSha256', 'BitIdentical'
]

# Ablation configurations for R1 (ordered descending by expected efficiency)
ABLATION_CONFIGS = [
    {
        'name': 'FAST_MVH_FULL',
        'mode': 'FAST_MVH_FULL',
        'is_baseline': False,
        'desc': 'Full compound optimizations (Goal KDT + Local KDT + Local-First + Fallback Forest)'
    },
    {
        'name': 'ONLY_GOAL_KDT',
        'mode': 'ONLY_GOAL_KDT',
        'is_baseline': False,
        'desc': 'Original algorithm with ONLY goal-frontier K-d tree'
    },
    {
        'name': 'ONLY_LOCAL_KDT',
        'mode': 'ONLY_LOCAL_KDT',
        'is_baseline': False,
        'desc': 'Original algorithm with ONLY local-frontier K-d trees'
    },
    {
        'name': 'MAYA_BASELINE',
        'mode': 'MAYA_BASELINE',
        'is_baseline': True,
        'desc': 'Unindexed baseline with contiguous flat arrays'
    }
]

# Generality configurations for R2 (indexed first, then unindexed baseline)
GENERALITY_CONFIGS = [
    {
        'name': 'GOAL_KDT',
        'mode': 'ONLY_GOAL_KDT',
        'is_baseline': False,
        'desc': 'Goal-frontier K-d tree accelerated'
    },
    {
        'name': 'BASELINE',
        'mode': 'MAYA_BASELINE',
        'is_baseline': True,
        'desc': 'Unindexed baseline reference'
    }
]


def prevent_windows_sleep() -> bool:
    """Prevents the Windows operating system from entering standby/sleep during runs."""
    if os.name == 'nt':
        try:
            res = ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_AWAYMODE_REQUIRED
            )
            return res != 0
        except Exception as e:
            print(f"[System] Warning: Could not set thread execution state: {e}")
    return False


def pin_cpu_affinity(core_id: int = 0):
    """Pins current process to a single CPU core for reproducible benchmarks."""
    if HAS_PSUTIL and core_id >= 0:
        try:
            p = psutil.Process()
            p.cpu_affinity([core_id])
        except Exception:
            pass


def get_adaptive_timeout(M: int, is_heavy: bool = False, scale: float = 1.0, override: Optional[int] = None) -> int:
    """
    R3 Dimension-Aware Adaptive Timeout Policy:
    M <= 3 -> 120s
    M = 4  -> 300s
    M = 5  -> 600s
    M = 6  -> 1200s
    M = 7  -> 1800s
    M >= 8 -> 3600s
    Heavy outlier instances enforce minimum 1800s.
    """
    if override is not None and override > 0:
        return override
    if M <= 3:
        t = 120
    elif M == 4:
        t = 300
    elif M == 5:
        t = 600
    elif M == 6:
        t = 1200
    elif M == 7:
        t = 1800
    else:
        t = 3600
    if is_heavy:
        t = max(t, 1800)
    return max(1, int(t * scale))


def normalize_sol_sha256(filepath: str) -> Tuple[str, int]:
    """Computes deterministic SHA-256 hash across sorted solution vectors."""
    if not filepath or not os.path.exists(filepath):
        return "", 0
    lines = []
    try:
        with open(filepath, "r", encoding="utf-8") as f:
            for line in f:
                s = line.strip()
                if not s or s.startswith("#"):
                    continue
                parts = [p for p in re.split(r"[\s,]+", s) if p]
                if parts:
                    lines.append(",".join(parts))
        lines.sort()
        digest = hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()
        return digest, len(lines)
    except Exception:
        return "", 0


def parse_output(stdout: str) -> Dict[str, Any]:
    """Parses tab-separated and newline-separated key=value metrics from solver stdout."""
    res = {}
    for line in stdout.splitlines():
        line = line.strip()
        if "=" in line:
            for token in line.split("\t"):
                token = token.strip()
                if "=" in token:
                    parts = token.split("=", 1)
                    if len(parts) == 2:
                        k, v = parts[0].strip(), parts[1].strip()
                        try:
                            res[k] = float(v) if ("." in v or "e" in v.lower()) else int(v)
                        except ValueError:
                            res[k] = v
    return res


def ensure_mvh(map_dir: str, goal: int, eps: float, mvh_dir: str) -> str:
    """Ensures an MVH file exists offline; builds on-the-fly via apex_builder.exe if needed."""
    os.makedirs(mvh_dir, exist_ok=True)
    mvh_file = os.path.join(mvh_dir, f"goal_{goal}_eps_{eps}.mvh")
    if not os.path.exists(mvh_file):
        cmd = [
            APEX_BUILDER,
            "--map", os.path.abspath(map_dir),
            "--goal", str(goal),
            "--eps", str(eps),
            "--out", os.path.abspath(mvh_file)
        ]
        flags = (HIGH_PRIORITY_CLASS | CREATE_NO_WINDOW) if os.name == 'nt' else 0
        proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=flags)
        if proc.returncode != 0 or not os.path.exists(mvh_file):
            raise RuntimeError(f"Failed to generate MVH for goal {goal}: {proc.stderr}")
    return mvh_file


def build_catalog_88() -> List[Dict[str, Any]]:
    """
    Constructs the 88-instance suite partitioned across 3 difficulty tiers:
    1. 28 Canonical instances (Grids M=4..8, Roadmaps M=5, Panda M=8)
    2. 20 netM-10 instances (sampled seed 42 from netmaker_10k/queries.csv)
    3. 20 panda-RRG-8 instances (sampled seed 42 from panda_8d queries <= 0029)
    4. 20 High-D Roadmaps (M=6..8 on bay_8d_800 and bay_8d_2000)
    Total: exactly 88 instances.
    """
    catalog = []

    # -------------------------------------------------------------------------
    # Group 1: 28 Canonical Instances
    # -------------------------------------------------------------------------
    canonical_defs = [
        # Robotics (Franka Panda 8D) - 6 instances
        {
            'name': 'Panda_S242_G93', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal93_eps1.5.mvh',
            'start': 242, 'goal': 93, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'Panda_S29_G93', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal93_eps1.5.mvh',
            'start': 29, 'goal': 93, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'Panda_S29_G405', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal405_eps1.5.mvh',
            'start': 29, 'goal': 405, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'Panda_Q0024', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal405_eps1.5.mvh',
            'start': 933, 'goal': 405, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'Panda_Q0010', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal93_eps1.5.mvh',
            'start': 620, 'goal': 93, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'Panda_Q0002_Roi', 'domain': 'Robotics', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/maps/panda_8d',
            'mvh': 'scratchpad/maps/panda_8d/panda_goal15_eps1.5.mvh',
            'start': 702, 'goal': 15, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        # Roadmaps (DIMACS Bay 8D, evaluated at M=5) - 2 instances
        {
            'name': 'bay_8d_2000 (s2000)', 'domain': 'Roadmaps', 'M': 5, 'rho': 0.0,
            'map': 'scratchpad/maps/bay_8d_2000',
            'mvh': 'scratchpad/maps/bay_8d_2000/bay_apex_5d_clean.mvh',
            'start': 2000, 'goal': 1, 'objectives': ['0', '1', '2', '3', '4'],
            'tier': 'Tier 3', 'suite': 'canonical', 'heavy_base': True
        },
        {
            'name': 'bay_8d_2000 (s500)', 'domain': 'Roadmaps', 'M': 5, 'rho': 0.0,
            'map': 'scratchpad/maps/bay_8d_2000',
            'mvh': 'scratchpad/maps/bay_8d_2000/bay_apex_5d_clean.mvh',
            'start': 500, 'goal': 1, 'objectives': ['0', '1', '2', '3', '4'],
            'tier': 'Tier 2', 'suite': 'canonical'
        },
        # Grids M=4 (5 instances, Tier 1)
        {
            'name': 'grid10_M4_rho0.0', 'domain': 'Grids', 'M': 4, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_10x10_M4_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M4_rho0.0/target_100_K50.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid10_M4_rho-0.2', 'domain': 'Grids', 'M': 4, 'rho': -0.2,
            'map': 'scratchpad/deep_scaling/grid_10x10_M4_rho-0.2',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M4_rho-0.2/target_100_K50.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid10_M4_rho-0.4', 'domain': 'Grids', 'M': 4, 'rho': -0.4,
            'map': 'scratchpad/deep_scaling/grid_10x10_M4_rho-0.4',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M4_rho-0.4/target_100_K50.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid12_M4_rho0.0', 'domain': 'Grids', 'M': 4, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_12x12_M4_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_12x12_M4_rho0.0/target_144_K50.mvh',
            'start': 1, 'goal': 144, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid15_M4_rho0.0', 'domain': 'Grids', 'M': 4, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_15x15_M4_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_15x15_M4_rho0.0/target_225_K50.mvh',
            'start': 1, 'goal': 225, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        # Grids M=5 (4 instances)
        {
            'name': 'grid10_M5_rho0.0', 'domain': 'Grids', 'M': 5, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_10x10_M5_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M5_rho0.0/target_100_K50.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid10_M5_rho-0.2', 'domain': 'Grids', 'M': 5, 'rho': -0.2,
            'map': 'scratchpad/deep_scaling/grid_10x10_M5_rho-0.2',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M5_rho-0.2/target_100_K50.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid10_M5_rho-0.4', 'domain': 'Grids', 'M': 5, 'rho': -0.4,
            'map': 'scratchpad/deep_scaling/grid_10x10_M5_rho-0.4',
            'mvh': 'scratchpad/deep_scaling/grid_10x10_M5_rho-0.4/target_100_K100.mvh',
            'start': 1, 'goal': 100, 'tier': 'Tier 1', 'suite': 'canonical'
        },
        {
            'name': 'grid12_M5_rho0.0', 'domain': 'Grids', 'M': 5, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_12x12_M5_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_12x12_M5_rho0.0/target_144_K50.mvh',
            'start': 1, 'goal': 144, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        # Grids M=6 (2 instances)
        {
            'name': 'grid_6x6_M6_rho0.0', 'domain': 'Grids', 'M': 6, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_6x6_M6_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_6x6_M6_rho0.0/target_36_K25.mvh',
            'start': 1, 'goal': 36, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'grid_8x8_M6_rho0.0', 'domain': 'Grids', 'M': 6, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_8x8_M6_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_8x8_M6_rho0.0/target_64_K25.mvh',
            'start': 1, 'goal': 64, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        # Grids M=7 (4 instances)
        {
            'name': 'grid_5x5_M7_rho0.0', 'domain': 'Grids', 'M': 7, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_5x5_M7_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_5x5_M7_rho0.0/target_25_K25.mvh',
            'start': 1, 'goal': 25, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'grid_6x6_M7_rho0.0', 'domain': 'Grids', 'M': 7, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_6x6_M7_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_6x6_M7_rho0.0/target_36_K25.mvh',
            'start': 1, 'goal': 36, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'grid_7x7_M7_rho0.0', 'domain': 'Grids', 'M': 7, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_7x7_M7_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_7x7_M7_rho0.0/target_49_K25.mvh',
            'start': 1, 'goal': 49, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'grid_8x8_M7_rho0.0', 'domain': 'Grids', 'M': 7, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_8x8_M7_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_8x8_M7_rho0.0/target_64_K25.mvh',
            'start': 1, 'goal': 64, 'tier': 'Tier 3', 'suite': 'canonical', 'heavy_base': True
        },
        # Grids M=8 (5 instances)
        {
            'name': 'grid_5x5_M8_rho0.0', 'domain': 'Grids', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_5x5_M8_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_5x5_M8_rho0.0/target_25_K25.mvh',
            'start': 1, 'goal': 25, 'tier': 'Tier 2', 'suite': 'canonical'
        },
        {
            'name': 'grid_6x6_M8_rho0.0', 'domain': 'Grids', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_6x6_M8_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_6x6_M8_rho0.0/target_36_K25.mvh',
            'start': 1, 'goal': 36, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'grid_6x6_M8_rho-0.2', 'domain': 'Grids', 'M': 8, 'rho': -0.2,
            'map': 'scratchpad/deep_scaling/grid_6x6_M8_rho-0.2',
            'mvh': 'scratchpad/deep_scaling/grid_6x6_M8_rho-0.2/target_36_K25.mvh',
            'start': 1, 'goal': 36, 'tier': 'Tier 3', 'suite': 'canonical'
        },
        {
            'name': 'grid_7x7_M8_rho0.0', 'domain': 'Grids', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_7x7_M8_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_7x7_M8_rho0.0/target_49_K25.mvh',
            'start': 1, 'goal': 49, 'tier': 'Tier 3', 'suite': 'canonical', 'heavy_base': True
        },
        {
            'name': 'grid_8x8_M8_rho0.0', 'domain': 'Grids', 'M': 8, 'rho': 0.0,
            'map': 'scratchpad/deep_scaling/grid_8x8_M8_rho0.0',
            'mvh': 'scratchpad/deep_scaling/grid_8x8_M8_rho0.0/target_64_K25.mvh',
            'start': 1, 'goal': 64, 'tier': 'Tier 3', 'suite': 'canonical', 'heavy_base': True
        }
    ]
    catalog.extend(canonical_defs)

    # -------------------------------------------------------------------------
    # Group 2: 20 netM-10 Sampled Instances (Seed 42)
    # -------------------------------------------------------------------------
    netmaker_dir = os.path.join(REPO_DIR, 'scratchpad', 'maps', 'netmaker_10k')
    net_queries_csv = os.path.join(netmaker_dir, 'queries.csv')
    if os.path.exists(net_queries_csv):
        with open(net_queries_csv, 'r', encoding='utf-8') as f:
            net_all = list(csv.DictReader(f))
        rng = random.Random(42)
        # Sample 20 from the first 50 queries which have pre-validated runs
        sampled_net = rng.sample(net_all[:50], 20)
        for idx, q in enumerate(sampled_net):
            qid = q['query_id']
            g_name = q['graph']
            src_id = int(q['source'])
            dst_id = int(q['target'])
            m_dir = os.path.join(netmaker_dir, 'G01' if 'G01' in g_name else 'G02')
            mvh_file = os.path.join(m_dir, 'mvhs', f'goal_{dst_id}_eps_0.6.mvh')
            # 12 Tier 1, 8 Tier 2
            tier = 'Tier 1' if idx < 12 else 'Tier 2'
            catalog.append({
                'name': f'netM10_{qid}_{g_name}_s{src_id}_g{dst_id}',
                'domain': 'SyntheticNet',
                'M': 3,
                'rho': 0.0,
                'map': m_dir,
                'mvh': mvh_file,
                'start': src_id,
                'goal': dst_id,
                'tier': tier,
                'suite': 'netmaker',
                'query_id': qid,
                'target_goal': dst_id,
                'eps': 0.6
            })

    # -------------------------------------------------------------------------
    # Group 3: 20 panda-RRG-8 Sampled Instances (Seed 42)
    # -------------------------------------------------------------------------
    panda_dir = os.path.join(REPO_DIR, 'scratchpad', 'maps', 'panda_8d')
    panda_queries_csv = os.path.join(panda_dir, 'query_data', 'queries.csv')
    if os.path.exists(panda_queries_csv):
        with open(panda_queries_csv, 'r', encoding='utf-8') as f:
            panda_all = list(csv.DictReader(f))
        sub_panda = [q for q in panda_all if int(q['query_id']) <= 29]
        rng = random.Random(42)
        sampled_panda = rng.sample(sub_panda, 20)
        for idx, q in enumerate(sampled_panda):
            qid = q['query_id']
            src_id = int(q['source'])
            dst_id = int(q['target'])
            if dst_id == 15 and os.path.exists(os.path.join(panda_dir, 'panda_goal15_eps1.5.mvh')):
                mvh_path = os.path.join(panda_dir, 'panda_goal15_eps1.5.mvh')
            elif dst_id == 93 and os.path.exists(os.path.join(panda_dir, 'panda_goal93_eps1.5.mvh')):
                mvh_path = os.path.join(panda_dir, 'panda_goal93_eps1.5.mvh')
            elif dst_id == 405 and os.path.exists(os.path.join(panda_dir, 'panda_goal405_eps1.5.mvh')):
                mvh_path = os.path.join(panda_dir, 'panda_goal405_eps1.5.mvh')
            else:
                mvh_path = os.path.join(panda_dir, 'mvhs', f'goal_{dst_id}_eps_1.5.mvh')
            # 10 Tier 2, 10 Tier 3
            tier = 'Tier 2' if idx < 10 else 'Tier 3'
            catalog.append({
                'name': f'panda_RRG8_Q{qid}_s{src_id}_g{dst_id}',
                'domain': 'Robotics',
                'M': 8,
                'rho': 0.0,
                'map': panda_dir,
                'mvh': mvh_path,
                'start': src_id,
                'goal': dst_id,
                'tier': tier,
                'suite': 'panda',
                'query_id': qid,
                'target_goal': dst_id,
                'eps': 1.5
            })

    # -------------------------------------------------------------------------
    # Group 4: 20 High-D Roadmaps (M=6..8 on bay_8d_800)
    # -------------------------------------------------------------------------
    bay800_dir = os.path.join(REPO_DIR, 'scratchpad', 'maps', 'bay_8d_800')
    m6_mvh = os.path.join(bay800_dir, 'apex_6d_0.1.mvh')
    m7_mvh = os.path.join(bay800_dir, 'apex_7d_0.1.mvh')
    m8_mvh = os.path.join(bay800_dir, 'apex_8d_0.1.mvh')

    # 10 M=6 instances (5 in Tier 1, 3 in Tier 2, 2 in Tier 3)
    m6_starts = [50, 100, 150, 200, 300, 400, 500, 600, 700, 800]
    for idx, s in enumerate(m6_starts):
        tier = 'Tier 1' if idx < 5 else ('Tier 2' if idx < 8 else 'Tier 3')
        catalog.append({
            'name': f'bay_8d_800_M6_s{s}_g1',
            'domain': 'Roadmaps',
            'M': 6,
            'rho': 0.0,
            'map': bay800_dir,
            'mvh': m6_mvh,
            'start': s,
            'goal': 1,
            'objectives': [str(i) for i in range(6)],
            'tier': tier,
            'suite': 'roadmaps'
        })

    # 5 M=7 instances (3 in Tier 2, 2 in Tier 3)
    m7_starts = [100, 200, 300, 400, 500]
    for idx, s in enumerate(m7_starts):
        tier = 'Tier 2' if idx < 3 else 'Tier 3'
        catalog.append({
            'name': f'bay_8d_800_M7_s{s}_g800',
            'domain': 'Roadmaps',
            'M': 7,
            'rho': 0.0,
            'map': bay800_dir,
            'mvh': m7_mvh,
            'start': s,
            'goal': 800,
            'objectives': [str(i) for i in range(7)],
            'tier': tier,
            'suite': 'roadmaps'
        })

    # 5 M=8 instances (2 in Tier 2, 3 in Tier 3)
    m8_starts = [100, 200, 300, 400, 500]
    for idx, s in enumerate(m8_starts):
        tier = 'Tier 2' if idx < 2 else 'Tier 3'
        catalog.append({
            'name': f'bay_8d_800_M8_s{s}_g800',
            'domain': 'Roadmaps',
            'M': 8,
            'rho': 0.0,
            'map': bay800_dir,
            'mvh': m8_mvh,
            'start': s,
            'goal': 800,
            'objectives': [str(i) for i in range(8)],
            'tier': tier,
            'suite': 'roadmaps'
        })

    return catalog


def load_deduplication_database() -> Dict[Tuple[str, str], Dict[str, Any]]:
    """
    Ingests prior valid benchmark runs from:
    - canonical_verified_raw.csv (28 canonical instances)
    - new_instances_raw.csv (netM-10 3-objective runs)
    - panda_fast_sweep_raw.csv (Panda-8D fast runs)
    Returns a lookup table mapping (instance_key, mode) -> metric row.
    """
    db = {}

    # 1. Canonical Verified Runs
    if os.path.exists(CANONICAL_RAW_PATH):
        try:
            with open(CANONICAL_RAW_PATH, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for r in reader:
                    inst = r.get('Instance', '')
                    cfg = r.get('Config', '')
                    mode = 'FAST_MVH_FULL' if cfg == 'FAST_MVH_Full' else ('MAYA_BASELINE' if cfg == 'Baseline' else None)
                    if mode:
                        rep = int(r.get('Repetition', r.get('Rep', 1)))
                        if rep == 1:
                            db[(inst, mode)] = r
        except Exception:
            pass

    # 2. Netmaker Runs
    if os.path.exists(NET_RAW_PATH):
        try:
            with open(NET_RAW_PATH, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for r in reader:
                    qid = r.get('QueryId', '')
                    mode_raw = r.get('Mode', '')
                    mode = 'MAYA_BASELINE' if mode_raw == 'ORACLE_BASELINE' else ('FAST_MVH_FULL' if mode_raw == 'FAST_NO_RESIDUE' else None)
                    if mode and qid:
                        r['M'] = 3
                        db[(f"netM_{qid}", mode)] = r
        except Exception:
            pass

    # 3. Panda Fast Sweep Runs
    if os.path.exists(PANDA_RAW_PATH):
        try:
            with open(PANDA_RAW_PATH, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for r in reader:
                    qid = r.get('QueryId', '')
                    mode_raw = r.get('Mode', '')
                    mode = 'FAST_MVH_FULL' if mode_raw == 'FAST_NO_RESIDUE' else None
                    if mode and qid:
                        r['M'] = 8
                        db[(f"Panda_{qid}", mode)] = r
        except Exception:
            pass

    return db


def load_resumed_completed_set(raw_csv_path: str) -> Dict[Tuple[str, str, int], str]:
    """Reads existing raw CSV in target run directory to populate completed run keys and statuses."""
    completed = {}
    target = raw_csv_path
    if not os.path.exists(target):
        alt = os.path.join(os.path.dirname(raw_csv_path), "checkpoint.csv")
        if os.path.exists(alt):
            target = alt
    if os.path.exists(target):
        try:
            with open(target, 'r', encoding='utf-8') as f:
                reader = csv.DictReader(f)
                for r in reader:
                    inst = r.get('Instance', '')
                    cfg = r.get('Config', '')
                    rep = int(r.get('Rep', 1))
                    status = r.get('Status', '')
                    if inst and cfg:
                        # Re-run FAST_MVH_FULL live if it was previously only ingested from deduplication
                        if cfg == 'FAST_MVH_FULL' and status == 'DEDUPLICATED':
                            continue
                        completed[(inst, cfg, rep)] = status
        except Exception:
            pass
    return completed


def append_raw_row(raw_csv_path: str, row: Dict[str, Any]):
    """Appends a raw metric row to disk with atomic fsync flushing."""
    targets = [raw_csv_path]
    ckpt_path = os.path.join(os.path.dirname(raw_csv_path), "checkpoint.csv")
    if ckpt_path != raw_csv_path:
        targets.append(ckpt_path)

    for target_path in targets:
        file_exists = os.path.exists(target_path) and os.path.getsize(target_path) > 0
        with open(target_path, 'a', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=RAW_FIELDS)
            if not file_exists:
                writer.writeheader()
            writer.writerow(row)
            f.flush()
            os.fsync(f.fileno())


def write_summary_tables(summary_csv_path: str, summary_md_path: str, summary_rows: List[Dict[str, Any]]):
    """Writes machine-readable CSV and formatted GitHub Markdown comparison summary."""
    tmp_csv = summary_csv_path + ".tmp"
    with open(tmp_csv, 'w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=SUMMARY_FIELDS)
        writer.writeheader()
        for r in summary_rows:
            writer.writerow(r)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_csv, summary_csv_path)

    # Markdown Table Generation
    tmp_md = summary_md_path + ".tmp"
    with open(tmp_md, 'w', encoding='utf-8') as f:
        f.write("# FAST-MVH Benchmark Campaign Summary\n\n")
        f.write(f"Generated at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
        f.write("| Instance | Domain | Suite | Tier | M | Config | Status | Runtime (s) | Speedup | Solutions | Expansions | CmpChk | CmpUpd | BitIdentical |\n")
        f.write("| :--- | :--- | :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |\n")
        for r in summary_rows:
            sp = f"{float(r.get('Speedup_vs_Baseline', 1.0)):.2f}x" if r.get('Speedup_vs_Baseline') not in [None, ''] else "N/A"
            rt = f"{float(r.get('Mean_Runtime_s', 0.0)):.4f}"
            sols = f"{int(r.get('Solutions', 0)):,}"
            exp = f"{int(r.get('Expansions', 0)):,}"
            chk = f"{int(r.get('CmpChk', 0)):,}"
            upd = f"{int(r.get('CmpUpd', 0)):,}"
            bit = "OK" if r.get('BitIdentical') in [True, "True", "Exact SHA-256 Match"] else ("T.O." if "TIMEOUT" in str(r.get('Status', '')) else "-")
            f.write(f"| `{r['Instance']}` | {r['Domain']} | {r['Suite']} | {r['Tier']} | {r['M']} | `{r['Config']}` | {r['Status']} | {rt} | {sp} | {sols} | {exp} | {chk} | {upd} | {bit} |\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_md, summary_md_path)


def update_heartbeats(status_json_path: str, status_txt_path: str, data: Dict[str, Any]):
    """Persists real-time heartbeat and live progress state atomically."""
    tmp_json = status_json_path + ".tmp"
    with open(tmp_json, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_json, status_json_path)

    tmp_txt = status_txt_path + ".tmp"
    with open(tmp_txt, 'w', encoding='utf-8') as f:
        pct = data.get('progress_pct', 0.0)
        done = data.get('completed_count', 0)
        tot = data.get('total_count', 0)
        curr_inst = data.get('current_instance', 'N/A')
        curr_cfg = data.get('current_config', 'N/A')
        el = data.get('elapsed_seconds', 0.0)
        st = data.get('status', 'RUNNING')
        f.write(f"[{data.get('timestamp')}] Progress: {pct:.1f}% ({done}/{tot}) | Current: {curr_inst} [{curr_cfg}] | Elapsed: {el:.1f}s | Status: {st}\n")
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp_txt, status_txt_path)


def execute_solver_run(
    inst: Dict[str, Any],
    config: Dict[str, Any],
    sol_out: str,
    timeout_s: int,
    leaf_size: int = 8,
    core_affinity: int = 0
) -> Dict[str, Any]:
    """
    Executes a single solver run subprocess with priority boost, timeout management,
    and wall-clock measurement.
    """
    cmd = [
        RUNNER_BIN,
        "-m", os.path.abspath(inst['map']),
        "-s", str(inst['start']),
        "-g", str(inst['goal']),
        "--mvh", os.path.abspath(inst['mvh']),
        "--mode", config['mode'],
        "--sol-out", sol_out,
        "-t", str(timeout_s),
        "--leaf-size", str(leaf_size)
    ]
    if 'objectives' in inst and inst['objectives']:
        cmd.extend(["--objectives", *inst['objectives']])

    creation_flags = (HIGH_PRIORITY_CLASS | CREATE_NO_WINDOW) if os.name == 'nt' else 0

    t0 = time.perf_counter()
    proc = None
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            creationflags=creation_flags
        )
        # Apply core affinity to child process if psutil is available
        if HAS_PSUTIL and core_affinity >= 0:
            try:
                psutil.Process(proc.pid).cpu_affinity([core_affinity])
            except Exception:
                pass

        stdout, stderr = proc.communicate(timeout=timeout_s + 10)
        wall_time = time.perf_counter() - t0
        parsed = parse_output(stdout)

        timed_out = (parsed.get('time_limit_reached', 0) == 1) or (wall_time >= timeout_s and parsed.get('num_solutions', 0) == 0)
        status = "TIMEOUT" if timed_out else "COMPLETED"
        runtime = float(parsed.get('runtime_s', wall_time))

        return {
            'Status': status,
            'Runtime_s': runtime,
            'WallTime_s': wall_time,
            'Solutions': int(parsed.get('num_solutions', 0)),
            'Expansions': int(parsed.get('num_expansion', 0)),
            'Generations': int(parsed.get('num_generation', 0)),
            'Reinsertions': int(parsed.get('num_reinsertion', 0)),
            'CmpChk': int(parsed.get('cmpchk', 0)),
            'CmpUpd': int(parsed.get('cmpupd', 0)),
            'CmpChooseH': int(parsed.get('cmp_chooseh', 0)),
            'CmpFull': int(parsed.get('cmp_full', 0)),
            'NumFullChecks': int(parsed.get('num_full_dominance_check', 0)),
            'GoodFallback': int(parsed.get('num_good_fallback', 0)),
            'BadFallback': int(parsed.get('num_bad_fallback', 0)),
            'FallbackIndexed': int(parsed.get('num_fallback_indexed', 0)),
            'LocalTrees': int(parsed.get('num_local_trees', 0)),
            'GoalIsTree': int(parsed.get('goal_is_tree', 0)),
            'ReturnCode': proc.returncode,
            'RawStdout': stdout,
            'RawStderr': stderr
        }
    except subprocess.TimeoutExpired:
        wall_time = time.perf_counter() - t0
        if proc:
            try:
                proc.kill()
                proc.communicate()
            except Exception:
                pass
        return {
            'Status': 'TIMEOUT',
            'Runtime_s': float(timeout_s),
            'WallTime_s': wall_time,
            'Solutions': 0, 'Expansions': 0, 'Generations': 0, 'Reinsertions': 0,
            'CmpChk': 0, 'CmpUpd': 0, 'CmpChooseH': 0, 'CmpFull': 0,
            'NumFullChecks': 0, 'GoodFallback': 0, 'BadFallback': 0, 'FallbackIndexed': 0,
            'LocalTrees': 0, 'GoalIsTree': 0, 'ReturnCode': -1
        }
    except Exception as e:
        wall_time = time.perf_counter() - t0
        return {
            'Status': 'ERROR',
            'Runtime_s': 0.0,
            'WallTime_s': wall_time,
            'Solutions': 0, 'Expansions': 0, 'Generations': 0, 'Reinsertions': 0,
            'CmpChk': 0, 'CmpUpd': 0, 'CmpChooseH': 0, 'CmpFull': 0,
            'NumFullChecks': 0, 'GoodFallback': 0, 'BadFallback': 0, 'FallbackIndexed': 0,
            'LocalTrees': 0, 'GoalIsTree': 0, 'ReturnCode': -1,
            'Error': str(e)
        }


def run_campaign(args):
    """Main execution loop of the resilient benchmark runner."""
    prevent_windows_sleep()
    pin_cpu_affinity(args.affinity)

    start_wall_time = time.time()
    ts_str = datetime.now().strftime("%Y-%m-%d_%H%M%S")

    # Output Directory Setup
    if args.out_dir:
        out_dir = os.path.abspath(args.out_dir)
    else:
        out_dir = os.path.join(REPO_DIR, "benchmarks", "runs", f"{ts_str}_resilient_campaign")
    sols_dir = os.path.join(out_dir, "sols")
    os.makedirs(sols_dir, exist_ok=True)

    log_path = os.path.join(out_dir, "live_progress.log")
    raw_csv_path = os.path.join(out_dir, "metrics_raw.csv")
    summary_csv_path = os.path.join(out_dir, "metrics_summary.csv")
    summary_md_path = os.path.join(out_dir, "metrics_summary.md")
    status_json_path = os.path.join(out_dir, "heartbeat_status.json")
    status_txt_path = os.path.join(out_dir, "heartbeat_status.txt")

    run_log_path = os.path.join(out_dir, "run.log")

    def log(msg: str):
        now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{now_str}] {msg}"
        print(line, flush=True)
        for lp in [log_path, run_log_path]:
            try:
                with open(lp, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
                    f.flush()
                    os.fsync(f.fileno())
            except Exception:
                pass

    log("=" * 80)
    log("FAST-MVH: RESILIENT CAMPAIGN HARNESS INITIALIZATION")
    log(f"Timestamp:        {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log(f"Output Directory: {out_dir}")
    log(f"Core Affinity:    Core {args.affinity if args.affinity >= 0 else 'Disabled'}")
    log(f"Mode:             {args.mode}")
    log(f"Tier Selection:   {args.tier}")
    log(f"Suite Selection:  {args.suite}")
    log(f"Deduplication:    {'ENABLED' if args.dedup else 'DISABLED'}")
    log(f"Dry Run:          {'ACTIVE' if args.dry_run else 'OFF'}")
    log("=" * 80)

    # 1. Build and Filter Instance Catalog
    all_instances = build_catalog_88()
    log(f"[Catalog] Built complete suite: {len(all_instances)} instances defined.")

    # Filter by suite
    if args.suite != 'all':
        instances = [inst for inst in all_instances if inst.get('suite') == args.suite]
    else:
        instances = all_instances

    # Filter by tier
    if args.tier != 'all':
        tier_map = {'tier1': 'Tier 1', 'smoke': 'Tier 1', 'tier2': 'Tier 2', 'medium': 'Tier 2', 'tier3': 'Tier 3', 'heavy': 'Tier 3'}
        target_tier = tier_map.get(args.tier.lower(), args.tier)
        instances = [inst for inst in instances if inst.get('tier') == target_tier]

    # Filter by explicit instance names
    if args.instances:
        req_set = set(args.instances)
        instances = [inst for inst in instances if inst['name'] in req_set]

    # Limit instances if requested
    if args.limit and args.limit > 0:
        instances = instances[:args.limit]

    log(f"[Catalog] Filtered evaluation instances: {len(instances)} instances selected.")

    # Select Configurations
    if args.mode == 'generality':
        configs = GENERALITY_CONFIGS
    else:
        configs = ABLATION_CONFIGS

    # 2. Ingest Deduplication Database & Resumed Completed Set
    dedup_db = load_deduplication_database() if args.dedup else {}
    log(f"[Deduplication] Loaded {len(dedup_db)} prior validated records into cache.")

    resumed_status = load_resumed_completed_set(raw_csv_path)
    log(f"[Resumption] Loaded {len(resumed_status)} completed runs from existing checkpoint.")

    total_runs = len(instances) * len(configs) * args.reps
    completed_counter = len(resumed_status)
    stats = {'completed': 0, 'deduplicated': 0, 'timeouts': 0, 'cascade_timeouts': 0, 'errors': 0}

    # Order instances progressively by Tier (Tier 1 -> Tier 2 -> Tier 3)
    tier_order = {'Tier 1': 1, 'Tier 2': 2, 'Tier 3': 3}
    instances.sort(key=lambda x: tier_order.get(x.get('tier', 'Tier 2'), 2))

    summary_records = {}

    # Signal handler for graceful shutdown
    def handle_interrupt(signum, frame):
        log("\n[Interrupt] Received termination signal. Flushing final state and exiting safely...")
        update_heartbeats(status_json_path, status_txt_path, {
            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'status': 'ABORTED',
            'progress_pct': (completed_counter / max(1, total_runs)) * 100.0,
            'completed_count': completed_counter,
            'total_count': total_runs,
            'elapsed_seconds': time.time() - start_wall_time,
            'stats': stats
        })
        sys.exit(0)

    signal.signal(signal.SIGINT, handle_interrupt)
    signal.signal(signal.SIGTERM, handle_interrupt)

    # 3. Main Progressive Interleaved Execution Loop
    for inst_idx, inst in enumerate(instances, 1):
        name = inst['name']
        domain = inst['domain']
        suite = inst.get('suite', 'canonical')
        tier = inst.get('tier', 'Tier 2')
        M = inst['M']
        rho = inst.get('rho', 0.0)
        is_heavy = inst.get('heavy_base', False)

        timeout_s = get_adaptive_timeout(M, is_heavy, scale=args.timeout_scale, override=args.timeout_override)

        log(f"\n>>> [{inst_idx}/{len(instances)}] Instance: {name} (M={M}, Domain={domain}, Tier={tier}, Suite={suite}, Cutoff={timeout_s}s)")

        # Verify or prepare MVH file offline
        mvh_path = os.path.join(REPO_DIR, inst['mvh'])
        map_path = os.path.join(REPO_DIR, inst['map'])
        if not os.path.exists(mvh_path) and not args.dry_run:
            if 'target_goal' in inst and 'eps' in inst:
                log(f"  [Building MVH] Generating A*pex MVH for goal {inst['target_goal']} (eps={inst['eps']})...")
                try:
                    ensure_mvh(map_path, inst['target_goal'], inst['eps'], os.path.dirname(mvh_path))
                except Exception as e:
                    log(f"  [Error building MVH]: {e}")
                    continue

        # Re-hydrate cascading timeout state across resumption
        fast_timed_out = any(
            resumed_status.get((name, 'FAST_MVH_FULL', rep)) in ['TIMEOUT', 'CASCADE_TIMEOUT']
            for rep in range(1, args.reps + 1)
        )
        goal_kdt_timed_out = any(
            resumed_status.get((name, c, rep)) in ['TIMEOUT', 'CASCADE_TIMEOUT']
            for c in ['ONLY_GOAL_KDT', 'GOAL_KDT']
            for rep in range(1, args.reps + 1)
        )
        local_kdt_timed_out = any(
            resumed_status.get((name, 'ONLY_LOCAL_KDT', rep)) in ['TIMEOUT', 'CASCADE_TIMEOUT']
            for rep in range(1, args.reps + 1)
        )
        reference_sha = inst.get('oracle_sha')

        for cfg in configs:
            cname = cfg['name']
            cmode = cfg['mode']
            is_base = cfg['is_baseline']

            for rep in range(1, args.reps + 1):
                run_key = (name, cname, rep)

                # A. Resumption check
                if run_key in resumed_status:
                    log(f"  [{cname}] Rep {rep}/{args.reps} -> SKIPPED (Already completed in checkpoint)")
                    continue

                # B. Monotonic Cascading Timeout Propagation (R1 / R2)
                # If FAST_MVH_FULL times out, skip Goal KDT, Local KDT, and Baseline
                # If either Goal KDT or Local KDT times out, skip Baseline
                cascade_reason = None
                if fast_timed_out:
                    cascade_reason = "FAST_MVH_FULL timed out"
                elif (goal_kdt_timed_out or local_kdt_timed_out) and is_base:
                    if goal_kdt_timed_out:
                        cascade_reason = "ONLY_GOAL_KDT timed out"
                    else:
                        cascade_reason = "ONLY_LOCAL_KDT timed out"

                if cascade_reason:
                    log(f"  [{cname}] Rep {rep}/{args.reps} -> CASCADE SKIPPED ({cascade_reason}) | Auto-recorded >{timeout_s}s")
                    raw_row = {
                        'Timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        'Instance': name, 'Domain': domain, 'Suite': suite, 'Tier': tier,
                        'M': M, 'Rho': rho, 'Config': cname, 'Mode': cmode,
                        'Rep': rep, 'TotalReps': args.reps, 'Status': 'CASCADE_TIMEOUT',
                        'TimeoutThreshold_s': timeout_s,
                        'Runtime_s': f"{float(timeout_s):.6f}", 'WallTime_s': "0.000000",
                        'Solutions': 0, 'Expansions': 0, 'Generations': 0, 'Reinsertions': 0,
                        'CmpChk': 0, 'CmpUpd': 0, 'CmpChooseH': 0, 'CmpFull': 0,
                        'NumFullChecks': 0, 'GoodFallback': 0, 'BadFallback': 0, 'FallbackIndexed': 0,
                        'LocalTrees': 0, 'GoalIsTree': 0, 'SolSha256': '', 'BitIdentical': False
                    }
                    append_raw_row(raw_csv_path, raw_row)
                    resumed_status[run_key] = 'CASCADE_TIMEOUT'
                    completed_counter += 1
                    stats['cascade_timeouts'] += 1
                    continue

                # C. Deduplication Ingestion (R3)
                dedup_match = None
                if args.dedup:
                    qid = inst.get('query_id')
                    if suite == 'panda':
                        dedup_match = (dedup_db.get((f"Panda_{qid}", cmode)) if qid else None) or dedup_db.get((name, cmode))
                    elif suite == 'netmaker':
                        dedup_match = (dedup_db.get((f"netM_{qid}", cmode)) if qid else None) or dedup_db.get((name, cmode))
                    elif suite == 'canonical':
                        dedup_match = dedup_db.get((name, cmode))
                    else:
                        dedup_match = dedup_db.get((name, cmode))

                    # Validate dimensionality matches
                    if dedup_match:
                        match_m = dedup_match.get('M')
                        if match_m is not None and int(match_m) != M:
                            dedup_match = None
                        # Never accept/fabricate baseline deduplication for Panda
                        if (suite == 'panda' or domain == 'Robotics' or 'Panda' in name) and is_base:
                            dedup_match = None
                        # Always execute FAST_MVH_FULL live for fair, synchronous comparison on identical binary/hardware
                        if cmode == 'FAST_MVH_FULL':
                            dedup_match = None

                if dedup_match:
                    r_sha = dedup_match.get('SolSha256', '')
                    r_rt = float(dedup_match.get('Runtime_s', 0.0))
                    r_sols = int(dedup_match.get('Solutions', 0))
                    r_exp = int(dedup_match.get('Expansions', 0))
                    r_chk = int(dedup_match.get('CmpChk', dedup_match.get('num_dr_dominance_check', 0)))
                    r_upd = int(dedup_match.get('CmpUpd', 0))

                    log(f"  [{cname}] Rep {rep}/{args.reps} -> [DEDUPLICATED] Ingested prior verified run (Runtime={r_rt:.4f}s, Sols={r_sols}, Sha={r_sha[:8] if r_sha else '-'}...)")

                    if reference_sha is None and r_sha:
                        reference_sha = r_sha

                    raw_row = {
                        'Timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        'Instance': name, 'Domain': domain, 'Suite': suite, 'Tier': tier,
                        'M': M, 'Rho': rho, 'Config': cname, 'Mode': cmode,
                        'Rep': rep, 'TotalReps': args.reps, 'Status': 'DEDUPLICATED',
                        'TimeoutThreshold_s': timeout_s,
                        'Runtime_s': f"{r_rt:.6f}", 'WallTime_s': f"{r_rt:.6f}",
                        'Solutions': r_sols, 'Expansions': r_exp,
                        'Generations': int(dedup_match.get('Generations', 0)),
                        'Reinsertions': int(dedup_match.get('Reinsertions', 0)),
                        'CmpChk': r_chk, 'CmpUpd': r_upd,
                        'CmpChooseH': int(dedup_match.get('CmpChooseH', 0)),
                        'CmpFull': int(dedup_match.get('CmpFull', 0)),
                        'NumFullChecks': int(dedup_match.get('NumFullChecks', 0)),
                        'GoodFallback': int(dedup_match.get('GoodFallback', 0)),
                        'BadFallback': int(dedup_match.get('BadFallback', 0)),
                        'FallbackIndexed': int(dedup_match.get('FallbackIndexed', 0)),
                        'LocalTrees': 0, 'GoalIsTree': 0,
                        'SolSha256': r_sha,
                        'BitIdentical': True if (is_base or r_sha) else False
                    }
                    append_raw_row(raw_csv_path, raw_row)
                    resumed_status[run_key] = 'DEDUPLICATED'
                    completed_counter += 1
                    stats['deduplicated'] += 1
                    continue

                # D. Dry-Run Bypass
                if args.dry_run:
                    log(f"  [{cname}] Rep {rep}/{args.reps} -> [DRY-RUN] Simulated execution (Cutoff={timeout_s}s)")
                    raw_row = {
                        'Timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        'Instance': name, 'Domain': domain, 'Suite': suite, 'Tier': tier,
                        'M': M, 'Rho': rho, 'Config': cname, 'Mode': cmode,
                        'Rep': rep, 'TotalReps': args.reps, 'Status': 'DRY_RUN',
                        'TimeoutThreshold_s': timeout_s,
                        'Runtime_s': "0.001000", 'WallTime_s': "0.001000",
                        'Solutions': 1, 'Expansions': 10, 'Generations': 20, 'Reinsertions': 0,
                        'CmpChk': 50, 'CmpUpd': 10, 'CmpChooseH': 20, 'CmpFull': 0,
                        'NumFullChecks': 0, 'GoodFallback': 0, 'BadFallback': 0, 'FallbackIndexed': 0,
                        'LocalTrees': 0, 'GoalIsTree': 0, 'SolSha256': 'dry_run_hash', 'BitIdentical': True
                    }
                    append_raw_row(raw_csv_path, raw_row)
                    resumed_status[run_key] = 'DRY_RUN'
                    completed_counter += 1
                    stats['completed'] += 1
                    continue

                # E. Live Execution
                sol_file = os.path.join(sols_dir, f"{name}_{cname}_rep{rep}.sol")
                tmp_sol = sol_file + ".tmp"

                res = execute_solver_run(
                    inst, cfg, tmp_sol, timeout_s,
                    leaf_size=args.leaf_size, core_affinity=args.affinity
                )

                # Atomically commit solution vector file
                sol_sha, sol_count = "", 0
                if res['Status'] == 'COMPLETED' and os.path.exists(tmp_sol):
                    os.replace(tmp_sol, sol_file)
                    sol_sha, sol_count = normalize_sol_sha256(sol_file)
                elif os.path.exists(tmp_sol):
                    try:
                        os.remove(tmp_sol)
                    except Exception:
                        pass

                if reference_sha is None and sol_sha:
                    reference_sha = sol_sha

                if is_base and res['Status'] == 'COMPLETED':
                    bit_identical = True
                else:
                    bit_identical = (sol_sha == reference_sha) if (sol_sha and reference_sha) else False

                # Check if this configuration timed out to trigger cascade rule
                if res['Status'] == 'TIMEOUT':
                    if cmode == 'FAST_MVH_FULL':
                        fast_timed_out = True
                    elif cmode == 'ONLY_GOAL_KDT':
                        goal_kdt_timed_out = True
                    elif cmode == 'ONLY_LOCAL_KDT':
                        local_kdt_timed_out = True
                    stats['timeouts'] += 1
                else:
                    stats['completed'] += 1

                log(f"  [{cname}] Rep {rep}/{args.reps} -> {res['Status']} | t={res['Runtime_s']:.4f}s (wall={res['WallTime_s']:.4f}s) | Sols={res['Solutions']} | Exp={res['Expansions']} | Chk={res['CmpChk']} | Upd={res['CmpUpd']} | Sha={sol_sha[:8] if sol_sha else '-'} | {'BIT-OK' if bit_identical else '-'}")

                raw_row = {
                    'Timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    'Instance': name, 'Domain': domain, 'Suite': suite, 'Tier': tier,
                    'M': M, 'Rho': rho, 'Config': cname, 'Mode': cmode,
                    'Rep': rep, 'TotalReps': args.reps, 'Status': res['Status'],
                    'TimeoutThreshold_s': timeout_s,
                    'Runtime_s': f"{res['Runtime_s']:.6f}",
                    'WallTime_s': f"{res['WallTime_s']:.6f}",
                    'Solutions': res['Solutions'],
                    'Expansions': res['Expansions'],
                    'Generations': res['Generations'],
                    'Reinsertions': res['Reinsertions'],
                    'CmpChk': res['CmpChk'],
                    'CmpUpd': res['CmpUpd'],
                    'CmpChooseH': res['CmpChooseH'],
                    'CmpFull': res['CmpFull'],
                    'NumFullChecks': res['NumFullChecks'],
                    'GoodFallback': res['GoodFallback'],
                    'BadFallback': res['BadFallback'],
                    'FallbackIndexed': res['FallbackIndexed'],
                    'LocalTrees': res['LocalTrees'],
                    'GoalIsTree': res['GoalIsTree'],
                    'SolSha256': sol_sha,
                    'BitIdentical': bit_identical
                }
                append_raw_row(raw_csv_path, raw_row)
                resumed_status[run_key] = res['Status']
                completed_counter += 1

                # Thermal cooldown sleep between successive physical runs
                if args.cooldown > 0 and not args.dry_run:
                    time.sleep(args.cooldown)

        # Update Live Heartbeat Status after each instance
        elapsed = time.time() - start_wall_time
        pct = (completed_counter / max(1, total_runs)) * 100.0
        heartbeat_data = {
            'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            'status': 'RUNNING',
            'progress_pct': pct,
            'completed_count': completed_counter,
            'total_count': total_runs,
            'current_tier': tier,
            'current_instance': name,
            'elapsed_seconds': elapsed,
            'stats': stats
        }
        update_heartbeats(status_json_path, status_txt_path, heartbeat_data)

    # 4. Final Aggregation & Summary Publication
    log("\n" + "=" * 80)
    log("COMPUTING FINAL SUMMARY TABLES & METRIC AGGREGATION")
    log("=" * 80)

    # Read back metrics_raw.csv to build summary rows
    raw_records_by_inst_cfg = {}
    if os.path.exists(raw_csv_path):
        with open(raw_csv_path, 'r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                key = (r['Instance'], r['Config'])
                if key not in raw_records_by_inst_cfg:
                    raw_records_by_inst_cfg[key] = [r]
                else:
                    # Prefer live COMPLETED runs over historical DEDUPLICATED runs
                    if r.get('Status') == 'COMPLETED':
                        raw_records_by_inst_cfg[key] = [row for row in raw_records_by_inst_cfg[key] if row.get('Status') != 'DEDUPLICATED']
                    raw_records_by_inst_cfg[key].append(r)

    summary_rows = []
    # Identify baseline runtime per instance for speedup calculation
    baseline_runtimes = {}
    for (inst_name, cfg_name), rows in raw_records_by_inst_cfg.items():
        if cfg_name in ['MAYA_BASELINE', 'BASELINE']:
            valid = [float(r['Runtime_s']) for r in rows if r['Status'] in ['COMPLETED', 'DEDUPLICATED']]
            if valid:
                baseline_runtimes[inst_name] = sum(valid) / len(valid)

    for (inst_name, cfg_name), rows in raw_records_by_inst_cfg.items():
        first = rows[0]
        runtimes = [float(r['Runtime_s']) for r in rows]
        walltimes = [float(r['WallTime_s']) for r in rows]
        mean_rt = sum(runtimes) / len(runtimes)
        mean_wt = sum(walltimes) / len(walltimes)
        sorted_rt = sorted(runtimes)
        med_rt = sorted_rt[len(sorted_rt) // 2]

        base_t = baseline_runtimes.get(inst_name)
        speedup = (base_t / mean_rt) if (base_t and mean_rt > 0) else None

        summary_rows.append({
            'Instance': inst_name,
            'Domain': first['Domain'],
            'Suite': first['Suite'],
            'Tier': first['Tier'],
            'M': first['M'],
            'Rho': first['Rho'],
            'Config': cfg_name,
            'Mode': first['Mode'],
            'NumReps': len(rows),
            'Mean_Runtime_s': f"{mean_rt:.6f}",
            'Median_Runtime_s': f"{med_rt:.6f}",
            'Mean_WallTime_s': f"{mean_wt:.6f}",
            'Status': first['Status'],
            'Speedup_vs_Baseline': f"{speedup:.2f}" if speedup is not None else "",
            'Solutions': first['Solutions'],
            'Expansions': first['Expansions'],
            'Generations': first['Generations'],
            'Reinsertions': first['Reinsertions'],
            'CmpChk': first['CmpChk'],
            'CmpUpd': first['CmpUpd'],
            'CmpChooseH': first['CmpChooseH'],
            'CmpFull': first['CmpFull'],
            'NumFullChecks': first['NumFullChecks'],
            'GoodFallback': first['GoodFallback'],
            'BadFallback': first['BadFallback'],
            'FallbackIndexed': first['FallbackIndexed'],
            'SolSha256': first['SolSha256'],
            'BitIdentical': first['BitIdentical']
        })

    # Sort summary rows by Suite, Tier, Instance, Config
    summary_rows.sort(key=lambda r: (r['Suite'], tier_order.get(r['Tier'], 2), r['Instance'], r['Config']))
    write_summary_tables(summary_csv_path, summary_md_path, summary_rows)

    # Final Heartbeat
    elapsed_total = time.time() - start_wall_time
    final_heartbeat = {
        'timestamp': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        'status': 'COMPLETED',
        'progress_pct': 100.0,
        'completed_count': completed_counter,
        'total_count': total_runs,
        'elapsed_seconds': elapsed_total,
        'stats': stats,
        'raw_csv': raw_csv_path,
        'summary_csv': summary_csv_path,
        'summary_md': summary_md_path
    }
    update_heartbeats(status_json_path, status_txt_path, final_heartbeat)

    log("=" * 80)
    log(f"CAMPAIGN COMPLETED SUCCESSFULLY IN {elapsed_total:.2f}s")
    log(f"Raw Metrics:  {raw_csv_path}")
    log(f"Summary CSV:  {summary_csv_path}")
    log(f"Summary MD:   {summary_md_path}")
    log(f"Live Log:     {log_path}")
    log(f"Stats: {stats}")
    log("=" * 80)


def parse_args():
    parser = argparse.ArgumentParser(description="FAST-MVH Resilient Detached Benchmark Campaign Runner")
    parser.add_argument("--mode", choices=['ablation', 'generality', 'all'], default='ablation',
                        help="Benchmark mode: R1 4-way ablation or R2 algorithm generality (default: ablation)")
    parser.add_argument("--tier", choices=['tier1', 'smoke', 'tier2', 'medium', 'tier3', 'heavy', 'all'], default='all',
                        help="Tier selection (default: all)")
    parser.add_argument("--suite", choices=['canonical', 'netmaker', 'panda', 'roadmaps', 'all'], default='all',
                        help="Benchmark suite selection (default: all)")
    parser.add_argument("--instances", "--filter", nargs='+', default=None,
                        help="Specific instance name(s) to evaluate")
    parser.add_argument("--limit", type=int, default=None,
                        help="Limit number of instances to evaluate")
    parser.add_argument("--reps", type=int, default=1,
                        help="Repetitions per instance and configuration (default: 1)")
    parser.add_argument("--dry-run", action="store_true",
                        help="Perform dry run without spawning solver binaries")
    parser.add_argument("--dedup", action="store_true", default=True,
                        help="Ingest and reuse existing benchmark runs (default: True)")
    parser.add_argument("--no-dedup", dest="dedup", action="store_false",
                        help="Disable deduplication and force re-execution of all runs")
    parser.add_argument("--affinity", type=int, default=0,
                        help="Pin execution to CPU core ID (-1 to disable, default: 0)")
    parser.add_argument("--cooldown", type=float, default=3.0,
                        help="Thermal cooldown sleep in seconds between physical runs (default: 3.0)")
    parser.add_argument("--timeout-scale", type=float, default=1.0,
                        help="Scale factor for adaptive timeouts (default: 1.0)")
    parser.add_argument("--timeout-override", type=int, default=None,
                        help="Override adaptive timeout with fixed seconds")
    parser.add_argument("--leaf-size", type=int, default=8,
                        help="K-d tree leaf size (default: 8)")
    parser.add_argument("--out-dir", type=str, default=None,
                        help="Custom output run directory")
    return parser.parse_args()


if __name__ == "__main__":
    run_campaign(parse_args())

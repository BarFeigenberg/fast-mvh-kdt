#!/usr/bin/env python3
"""
Build standardized multi-playground instances and stratified queries under
benchmarks/instances/mvh_survey/ from downloaded DIMACS US road maps,
MovingAI grids, synthetic correlated grids, Robotics (Panda 8D + 3D-UAV + Technion),
and Complex Networks (NetMaker-10k + Random Geometric Graphs).
Writes manifest.json consumed by run_mvh_scaling_campaign.py.
"""
import collections
import csv
import gzip
import json
import math
import os
import random
import shutil
import zipfile
from typing import List, Tuple

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EXT = os.path.join(REPO, "benchmarks", "external")
OUT = os.path.join(REPO, "benchmarks", "instances", "mvh_survey")


def write_gr(path: str, n: int, edges: List[Tuple[int, int, int]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(f"p sp {n} {len(edges)}\n")
        for u, v, w in edges:
            f.write(f"a {u} {v} {w}\n")


def load_dimacs_pair(d_gz: str, t_gz: str) -> Tuple[int, List[Tuple[int, int, int, int]]]:
    def read_arcs(gz_path: str):
        arcs = []
        n = 0
        with gzip.open(gz_path, "rt", encoding="utf-8", errors="ignore") as f:
            for ln in f:
                if ln.startswith("p "):
                    parts = ln.split()
                    if len(parts) >= 3:
                        n = max(n, int(parts[2]))
                elif ln.startswith("a "):
                    parts = ln.split()
                    u, v, w = int(parts[1]), int(parts[2]), int(parts[3])
                    n = max(n, u, v)
                    arcs.append((u, v, max(1, w)))
        return n, arcs

    n1, ad = read_arcs(d_gz)
    n2, at = read_arcs(t_gz)
    n = max(n1, n2)
    merged = []
    for (u1, v1, wd), (u2, v2, wt) in zip(ad, at):
        if u1 != u2 or v1 != v2:
            raise RuntimeError(f"DIMACS mismatch {u1}->{v1} vs {u2}->{v2}")
        merged.append((u1, v1, wd, wt))
    return n, merged


def load_warthog_xy(xy_path: str) -> Tuple[int, List[Tuple[int, int, int, int]]]:
    n = 0
    seen_arcs = {}
    with open(xy_path, "r", encoding="utf-8", errors="ignore") as f:
        for ln in f:
            if ln.startswith("nodes "):
                parts = ln.split()
                if len(parts) >= 2:
                    n = max(n, int(parts[1]))
            elif ln.startswith("e "):
                parts = ln.split()
                if len(parts) >= 5:
                    u = int(parts[1]) + 1
                    v = int(parts[2]) + 1
                    if u == v:
                        continue
                    wd = max(1, int(parts[3]))
                    wt = max(1, int(parts[4]))
                    n = max(n, u, v)
                    key = (u, v)
                    if key not in seen_arcs:
                        seen_arcs[key] = (wd, wt)
                    else:
                        od, ot = seen_arcs[key]
                        if wd + wt < od + ot:
                            seen_arcs[key] = (wd, wt)
    arcs = [(u, v, wd, wt) for (u, v), (wd, wt) in seen_arcs.items()]
    return n, arcs


def load_tntp_net(tntp_path: str) -> Tuple[int, List[Tuple[int, int, int, int, int]]]:
    """Parse TNTP _net.tntp into largest strongly/weakly connected 1-indexed component:
    returns (n, [(u, v, c0_dist, c1_fft, c2_cong_toll), ...])."""
    in_data = False
    raw_edges = {}
    with open(tntp_path, "r", encoding="utf-8", errors="ignore") as f:
        for ln in f:
            s = ln.strip()
            if not in_data:
                if "<END OF METADATA>" in s.upper():
                    in_data = True
                continue
            if not s or s.startswith("~"):
                continue
            s = s.rstrip(";").strip()
            if not s:
                continue
            parts = s.split()
            if len(parts) < 5:
                continue
            try:
                u = int(float(parts[0]))
                v = int(float(parts[1]))
                if u <= 0 or v <= 0 or u == v:
                    continue
                cap = float(parts[2]) if len(parts) > 2 else 1000.0
                length = float(parts[3]) if len(parts) > 3 else 0.0
                fft = float(parts[4]) if len(parts) > 4 else 0.0
                b_coef = float(parts[5]) if len(parts) > 5 else 0.15
                speed = float(parts[7]) if len(parts) > 7 else 0.0
                toll = float(parts[8]) if len(parts) > 8 else 0.0
            except ValueError:
                continue

            c0 = max(1, int(round(length * 1000.0))) if length > 0.0 else 1
            if fft > 0.0:
                c1 = max(1, int(round(fft * 1000.0)))
            elif speed > 0.0 and length > 0.0:
                c1 = max(1, int(round((length / speed) * 60000.0)))
            elif length > 0.0:
                c1 = max(1, int(round(length * 1500.0)))
            else:
                c1 = 1
            c2 = max(1, int(round(
                max(0.0, toll) * 100.0 +
                max(1.0, length * 1000.0) * (10000.0 / max(100.0, cap)) * (1.0 + 0.5 * max(0.0, b_coef))
            )))
            key = (u, v)
            if key not in raw_edges:
                raw_edges[key] = (c0, c1, c2)

    if not raw_edges:
        return 0, []

    # Keep largest weakly connected component & remap cleanly to 1..N
    nodes = set()
    adj_u = collections.defaultdict(list)
    for (u, v) in raw_edges:
        nodes.add(u)
        nodes.add(v)
        adj_u[u].append(v)
        adj_u[v].append(u)

    best_comp = []
    vis = set()
    for s in sorted(nodes):
        if s in vis:
            continue
        comp = []
        vis.add(s)
        q = collections.deque([s])
        while q:
            x = q.popleft()
            comp.append(x)
            for y in adj_u[x]:
                if y not in vis:
                    vis.add(y)
                    q.append(y)
        if len(comp) > len(best_comp):
            best_comp = comp

    remap = {old: i + 1 for i, old in enumerate(sorted(best_comp))}
    arcs = []
    for (u, v), (c0, c1, c2) in raw_edges.items():
        if u in remap and v in remap:
            arcs.append((remap[u], remap[v], c0, c1, c2))
    return len(remap), arcs


def make_road_extra_objectives(arcs: List[Tuple[int, int, int, int]], seed: int) -> List[List[int]]:
    # Objective 2 (economic/anti-correlated toll/slope), Objective 3..5 (correlated/tradeoff)
    rng = random.Random(seed)
    extra = []
    for u, v, wd, wt in arcs:
        # Inverse speed proxy + deterministic road trade-off (economic, grade, noise, emissions)
        speed_inv = max(1, (wd * 100) // max(1, wt))
        c2 = max(1, int(0.4 * wt + 0.6 * rng.randint(50, 1000)))
        c3 = max(1, int(max(1, 2000 - min(1800, wd // 5)) + rng.randint(1, 300)))
        c4 = max(1, speed_inv + rng.randint(1, 200))
        c5 = max(1, (wd + wt) // 2 + rng.randint(1, 400))
        extra.append([c2, c3, c4, c5])
    return extra


def bfs_connected_subgraph(n: int, arcs: List[Tuple[int, int, int, int]], extra: List[List[int]],
                           target_n: int, seed: int) -> Tuple[int, List[Tuple[int, int, List[int]]]]:
    adj = [[] for _ in range(n + 1)]
    for idx, (u, v, wd, wt) in enumerate(arcs):
        adj[u].append((v, idx))
        adj[v].append((u, idx))
    rng = random.Random(seed)
    start = rng.randint(1, n)
    while not adj[start]:
        start = rng.randint(1, n)

    seen = {start: 1}
    order = [start]
    q = collections.deque([start])
    while q and len(order) < target_n:
        u = q.popleft()
        for v, _ in adj[u]:
            if v not in seen:
                seen[v] = len(order) + 1
                order.append(v)
                q.append(v)
                if len(order) >= target_n:
                    break

    sub_edges = []
    for idx, (u, v, wd, wt) in enumerate(arcs):
        if u in seen and v in seen:
            sub_edges.append((seen[u], seen[v], [wd, wt] + extra[idx]))
    return len(order), sub_edges


def pick_stratified_queries(n: int, arcs_simple: List[Tuple[int, int, int]],
                            num_per_tier: int, seed: int) -> List[Tuple[str, int, int, str]]:
    adj = [[] for _ in range(n + 1)]
    for u, v, w in arcs_simple:
        adj[u].append(v)
    rng = random.Random(seed)

    # Pick stratified BFS hop distances from a handful of well-connected sources
    queries = []
    tiers = ["short", "medium", "long"]
    buckets = {t: [] for t in tiers}

    tries = 0
    while min(len(buckets[t]) for t in tiers) < num_per_tier and tries < 80:
        tries += 1
        s = rng.randint(1, n)
        if not adj[s]:
            continue
        dist = [-1] * (n + 1)
        dist[s] = 0
        q = collections.deque([s])
        reached = []
        while q:
            u = q.popleft()
            if u != s:
                reached.append((dist[u], u))
            for v in adj[u]:
                if dist[v] < 0:
                    dist[v] = dist[u] + 1
                    q.append(v)
        if len(reached) < max(20, n // 10):
            continue
        reached.sort()
        m = len(reached)
        lo_idx = int(0.15 * m)
        mid_idx = int(0.50 * m)
        hi_idx = int(0.88 * m)
        if len(buckets["short"]) < num_per_tier:
            buckets["short"].append((s, reached[lo_idx][1]))
        if len(buckets["medium"]) < num_per_tier:
            buckets["medium"].append((s, reached[mid_idx][1]))
        if len(buckets["long"]) < num_per_tier:
            buckets["long"].append((s, reached[hi_idx][1]))

    q_id = 0
    for t in tiers:
        for s, g in buckets[t][:num_per_tier]:
            q_id += 1
            queries.append((f"{t}_{q_id}", s, g, t))
    return queries


def write_queries_csv(path: str, queries: List[Tuple[str, int, int, str]]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["query_id", "start", "goal", "tier"])
        for q in queries:
            w.writerow(q)


def parse_ahmadi_queries(map_code: str, max_q: int = 9) -> List[Tuple[str, int, int, str]]:
    bdir = os.path.join(EXT, "boba_ahmadi")
    if not os.path.exists(bdir):
        return []
    candidates = []
    for root, _, files in os.walk(bdir):
        for fn in files:
            if map_code.lower() in fn.lower() and (fn.endswith(".txt") or fn.endswith(".csv") or "quer" in fn.lower() or "inst" in fn.lower()):
                candidates.append(os.path.join(root, fn))
    pairs = []
    for cp in candidates:
        with open(cp, "r", encoding="utf-8", errors="ignore") as f:
            for ln in f:
                parts = ln.strip().replace(",", " ").split()
                if len(parts) >= 2 and parts[0].isdigit() and parts[1].isdigit():
                    s, g = int(parts[0]), int(parts[1])
                    if s > 0 and g > 0 and s != g:
                        pairs.append((s, g))
    if len(pairs) >= max_q:
        step = max(1, len(pairs) // max_q)
        sel = [pairs[i * step] for i in range(max_q)]
        tiers = ["short", "short", "short", "medium", "medium", "medium", "long", "long", "long"]
        return [(f"boba_{i+1}", s, g, tiers[i] if i < len(tiers) else "std") for i, (s, g) in enumerate(sel)]
    return []


def gen_correlated_grid(out_dir: str, rows: int, cols: int, M: int, rho: float, seed: int) -> Tuple[str, List[Tuple[str, int, int, str]]]:
    os.makedirs(out_dir, exist_ok=True)
    rng = random.Random(seed)
    n = rows * cols
    edges_per_m = [[] for _ in range(M)]
    r1 = rho
    r2 = math.sqrt(max(0.0, 1.0 - rho * rho))

    def sample_vec():
        z0 = rng.gauss(0.0, 1.0)
        z1 = rng.gauss(0.0, 1.0)
        v0 = max(1, min(100, int(round(50.0 + 18.0 * z0))))
        v1 = max(1, min(100, int(round(50.0 + 18.0 * (r1 * z0 + r2 * z1)))))
        vec = [v0, v1]
        for _ in range(2, M):
            zm = rng.gauss(0.0, 1.0)
            # Alternate mild anti-correlation with z0 or independent
            vec.append(max(1, min(100, int(round(50.0 + 18.0 * (0.5 * r1 * z0 + math.sqrt(max(0.0, 1.0 - 0.25 * r1 * r1)) * zm))))))
        return vec

    for r in range(rows):
        for c in range(cols):
            u = r * cols + c + 1
            for nr, nc in ((r, c + 1), (r + 1, c)):
                if nr < rows and nc < cols:
                    v = nr * cols + nc + 1
                    vec = sample_vec()
                    for m in range(M):
                        edges_per_m[m].append((u, v, vec[m]))
                        edges_per_m[m].append((v, u, vec[m]))

    for m in range(M):
        write_gr(os.path.join(out_dir, f"obj_{m}.gr"), n, edges_per_m[m])

    # 3 distinct queries spanning corner-to-corner + internal diagonal + long off-corner
    queries = [
        ("diag_full", 1, n, "long"),
        ("anti_diag", cols, (rows - 1) * cols + 1, "long"),
        ("mid_span", (rows // 5) * cols + (cols // 5) + 1, ((4 * rows) // 5) * cols + ((4 * cols) // 5) + 1, "medium"),
    ]
    qpath = os.path.join(out_dir, "queries.csv")
    write_queries_csv(qpath, queries)
    return qpath, queries


def parse_movingai_map(path: str) -> Tuple[int, int, List[str]]:
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        lines = [ln.rstrip("\r\n") for ln in f]
    h = w = 0
    grid_start = 0
    for idx, ln in enumerate(lines):
        if ln.startswith("height "):
            h = int(ln.split()[1])
        elif ln.startswith("width "):
            w = int(ln.split()[1])
        elif ln.strip() == "map":
            grid_start = idx + 1
            break
    return h, w, lines[grid_start:grid_start + h]


def convert_movingai_map(map_path: str, out_dir: str, seed: int, max_dim_cap: int = 256) -> Tuple[int, int, str]:
    h, w, rows = parse_movingai_map(map_path)
    # Optional downsample by 2x if > max_dim_cap (e.g., 512x512 -> 256x256 if needed, or keep native <= 512)
    stride = 1
    if max(h, w) > max_dim_cap:
        stride = max(1, max(h, w) // max_dim_cap)
    sh, sw = h // stride, w // stride

    passable = {}
    vid = 0
    for r in range(sh):
        for c in range(sw):
            ch = rows[r * stride][c * stride] if r * stride < len(rows) and c * stride < len(rows[r * stride]) else '@'
            if ch in ('.', 'G', 'S'):
                vid += 1
                passable[(r, c)] = vid
    if vid < 20:
        return 0, 0, ""

    # Keep largest connected component
    adj_tmp = [[] for _ in range(vid + 1)]
    raw_pairs = []
    for (r, c), u in passable.items():
        for dr, dc in ((0, 1), (1, 0)):
            nb = (r + dr, c + dc)
            if nb in passable:
                v = passable[nb]
                adj_tmp[u].append(v)
                adj_tmp[v].append(u)
                raw_pairs.append((u, v))

    best_comp = []
    visited = [False] * (vid + 1)
    for s in range(1, vid + 1):
        if visited[s]:
            continue
        comp = []
        q = collections.deque([s])
        visited[s] = True
        while q:
            u = q.popleft()
            comp.append(u)
            for v in adj_tmp[u]:
                if not visited[v]:
                    visited[v] = True
                    q.append(v)
        if len(comp) > len(best_comp):
            best_comp = comp

    remap = {u: i + 1 for i, u in enumerate(best_comp)}
    n = len(best_comp)
    rng = random.Random(seed)
    M = 6
    edges_m = [[] for _ in range(M)]
    for u, v in raw_pairs:
        if u in remap and v in remap:
            ru, rv = remap[u], remap[v]
            z0 = rng.gauss(0.0, 1.0)
            z1 = rng.gauss(0.0, 1.0)
            c0 = max(1, min(100, int(round(50.0 + 18.0 * z0))))
            c1 = max(1, min(100, int(round(50.0 + 18.0 * (-0.5 * z0 + 0.866 * z1)))))
            vec = [c0, c1] + [max(1, min(100, int(round(50.0 + 18.0 * rng.gauss(0.0, 1.0))))) for _ in range(4)]
            for m in range(M):
                edges_m[m].append((ru, rv, vec[m]))
                edges_m[m].append((rv, ru, vec[m]))

    os.makedirs(out_dir, exist_ok=True)
    for m in range(M):
        write_gr(os.path.join(out_dir, f"obj_{m}.gr"), n, edges_m[m])

    simple = [(u, v, c) for u, v, c in edges_m[0]]
    queries = pick_stratified_queries(n, simple, 1, seed + 7)
    # 3 stratified queries covering short/medium/long
    qpath = os.path.join(out_dir, "queries.csv")
    write_queries_csv(qpath, queries)
    return n, len(queries), qpath


def gen_uav_3d(out_dir: str, nx: int, ny: int, nz: int, seed: int) -> Tuple[int, str]:
    rng = random.Random(seed)
    blocked = set()
    # Deterministic obstacle pillars
    for x in range(nx):
        for y in range(ny):
            if (x != 0 or y != 0) and (x != nx - 1 or y != ny - 1):
                if ((x * 7 + y * 13) % 11 == 0) and rng.random() < 0.7:
                    for z in range(max(1, nz - 1)):
                        blocked.add((x, y, z))

    nodes = {}
    vid = 0
    for z in range(nz):
        for y in range(ny):
            for x in range(nx):
                if (x, y, z) not in blocked:
                    vid += 1
                    nodes[(x, y, z)] = vid

    M = 6
    edges_m = [[] for _ in range(M)]
    for (x, y, z), u in nodes.items():
        for dx, dy, dz in ((1, 0, 0), (0, 1, 0), (0, 0, 1), (1, 1, 0)):
            nb = (x + dx, y + dy, z + dz)
            if nb in nodes:
                v = nodes[nb]
                dist = 14 if (dx + dy + dz) > 1 else 10
                climb = 25 if dz > 0 else 8
                risk = max(1, 35 - 5 * z + rng.randint(1, 12))
                clear = max(1, 10 + 4 * z + rng.randint(1, 15))
                turn = rng.randint(5, 30)
                time_c = max(1, dist + (8 if dz != 0 else 0) + rng.randint(0, 6))
                vec = [dist, climb, risk, clear, turn, time_c]
                vec_rev = [dist, 8 if dz > 0 else 25, risk, clear, turn, time_c]
                for m in range(M):
                    edges_m[m].append((u, v, vec[m]))
                    edges_m[m].append((v, u, vec_rev[m]))

    os.makedirs(out_dir, exist_ok=True)
    for m in range(M):
        write_gr(os.path.join(out_dir, f"obj_{m}.gr"), vid, edges_m[m])

    simple = [(u, v, c) for u, v, c in edges_m[0]]
    qs = pick_stratified_queries(vid, simple, 2, seed + 99)
    qpath = os.path.join(out_dir, "queries.csv")
    write_queries_csv(qpath, qs)
    return vid, qpath


def gen_rgg(out_dir: str, n: int, radius: float, M: int, seed: int) -> Tuple[int, str]:
    rng = random.Random(seed)
    pts = [(rng.random(), rng.random()) for _ in range(n)]
    edges_m = [[] for _ in range(M)]
    r2 = radius * radius
    for i in range(n):
        xi, yi = pts[i]
        for j in range(i + 1, n):
            dx, dy = xi - pts[j][0], yi - pts[j][1]
            d2 = dx * dx + dy * dy
            if d2 <= r2:
                d = max(1, int(round(1000.0 * math.sqrt(d2))))
                # Anti-correlated geometric penalty + random independent axes
                c1 = max(1, int(round(max(50.0, 1200.0 - d) * (0.6 + 0.8 * rng.random()))))
                vec = [d, c1] + [max(1, rng.randint(20, 800)) for _ in range(2, M)]
                for m in range(M):
                    edges_m[m].append((i + 1, j + 1, vec[m]))
                    edges_m[m].append((j + 1, i + 1, vec[m]))

    os.makedirs(out_dir, exist_ok=True)
    for m in range(M):
        write_gr(os.path.join(out_dir, f"obj_{m}.gr"), n, edges_m[m])
    simple = [(u, v, c) for u, v, c in edges_m[0]]
    qs = pick_stratified_queries(n, simple, 1, seed + 5)
    qpath = os.path.join(out_dir, "queries.csv")
    write_queries_csv(qpath, qs)
    return n, qpath


def main() -> int:
    os.makedirs(OUT, exist_ok=True)
    manifest = {"us_roads_full": [], "us_roads_sub": [], "grids": [], "movingai": [], "robotics": [], "networks": []}

    # 1. US Road Maps: DIMACS BAY + Warthog NY.xy + 7 US TransportationNetworks (TNTP)
    dimacs_dir = os.path.join(EXT, "dimacs")
    for idx, reg in enumerate(("NY", "BAY", "COL", "FLA", "NW", "CAL", "NE")):
        d_gz = os.path.join(dimacs_dir, f"USA-road-d.{reg}.gr.gz")
        t_gz = os.path.join(dimacs_dir, f"USA-road-t.{reg}.gr.gz")
        if os.path.exists(d_gz) and os.path.exists(t_gz):
            n, arcs = load_dimacs_pair(d_gz, t_gz)
        elif reg == "NY" and os.path.exists(os.path.join(EXT, "boba_ahmadi", "maps", "NY.xy")):
            n, arcs = load_warthog_xy(os.path.join(EXT, "boba_ahmadi", "maps", "NY.xy"))
        else:
            continue

        extra = make_road_extra_objectives(arcs, seed=100 + idx)

        # Full map (M=2 for all, M=3 for NY, BAY, COL)
        full_dir = os.path.join(OUT, "us_roads", f"{reg}_full")
        if not os.path.exists(os.path.join(full_dir, "obj_0.gr")):
            write_gr(os.path.join(full_dir, "obj_0.gr"), n, [(u, v, wd) for u, v, wd, _ in arcs])
            write_gr(os.path.join(full_dir, "obj_1.gr"), n, [(u, v, wt) for u, v, _, wt in arcs])
            write_gr(os.path.join(full_dir, "obj_2.gr"), n, [(arcs[i][0], arcs[i][1], extra[i][0]) for i in range(len(arcs))])

        qpath_full = os.path.join(full_dir, "queries.csv")
        if not os.path.exists(qpath_full):
            qs = parse_ahmadi_queries(reg, 6)
            # Validate 1-indexed query endpoints exist in graph
            qs = [(qid, s, g, tier) for (qid, s, g, tier) in qs if 1 <= s <= n and 1 <= g <= n]
            if len(qs) < 3:
                qs = pick_stratified_queries(n, [(u, v, wd) for u, v, wd, _ in arcs], 2, seed=200 + idx)
            write_queries_csv(qpath_full, qs)

        manifest["us_roads_full"].append({
            "id": f"US_{reg}_full", "reg": reg, "dir": full_dir, "queries": qpath_full,
            "V": n, "E": len(arcs), "M_list": [2, 3] if reg in ("NY", "BAY", "COL") else [2]
        })

        # Subgraphs: 5000 nodes for M=3, 1500 nodes for M=4..6
        for sub_n, tag, m_list in ((5000, "sub5k", [3]), (1500, "sub1500", [4, 5, 6])):
            sub_dir = os.path.join(OUT, "us_roads", f"{reg}_{tag}")
            if not os.path.exists(os.path.join(sub_dir, "obj_0.gr")):
                sn, sedges = bfs_connected_subgraph(n, arcs, extra, sub_n, seed=300 + idx + sub_n)
                for m in range(6):
                    write_gr(os.path.join(sub_dir, f"obj_{m}.gr"), sn, [(u, v, cs[m]) for u, v, cs in sedges])
                sqs = pick_stratified_queries(sn, [(u, v, cs[0]) for u, v, cs in sedges], 2, seed=400 + idx + sub_n)
                write_queries_csv(os.path.join(sub_dir, "queries.csv"), sqs)
            manifest["us_roads_sub"].append({
                "id": f"US_{reg}_{tag}", "reg": reg, "dir": sub_dir,
                "queries": os.path.join(sub_dir, "queries.csv"),
                "M_list": m_list
            })

    # 1b. US TransportationNetworks (TNTP) Real City Networks
    tntp_dir = os.path.join(EXT, "tntp")
    if os.path.exists(tntp_dir):
        for idx, fn in enumerate(sorted(os.listdir(tntp_dir))):
            if not fn.endswith("_net.tntp"):
                continue
            city = fn.replace("_net.tntp", "")
            n, tarcs = load_tntp_net(os.path.join(tntp_dir, fn))
            if n < 15 or not tarcs:
                continue
            arcs_base = [(u, v, c0, c1) for u, v, c0, c1, _ in tarcs]
            extra = make_road_extra_objectives(arcs_base, seed=2000 + idx)
            # Preserve genuine TNTP c2 (congestion+toll proxy) as objective 2!
            full_extra = [[tarcs[i][4], extra[i][1], extra[i][2], extra[i][3]] for i in range(len(tarcs))]

            full_dir = os.path.join(OUT, "us_roads", f"TNTP_{city}")
            if not os.path.exists(os.path.join(full_dir, "obj_0.gr")):
                write_gr(os.path.join(full_dir, "obj_0.gr"), n, [(u, v, c0) for u, v, c0, _, _ in tarcs])
                write_gr(os.path.join(full_dir, "obj_1.gr"), n, [(u, v, c1) for u, v, _, c1, _ in tarcs])
                for m in range(2, 6):
                    write_gr(os.path.join(full_dir, f"obj_{m}.gr"), n, [(tarcs[i][0], tarcs[i][1], full_extra[i][m - 2]) for i in range(len(tarcs))])
            qpath_t = os.path.join(full_dir, "queries.csv")
            if not os.path.exists(qpath_t):
                qs = pick_stratified_queries(n, [(u, v, c0) for u, v, c0, _, _ in tarcs], 2, seed=2100 + idx)
                write_queries_csv(qpath_t, qs)

            mlist = [2, 3, 4, 5, 6] if n <= 1200 else [2, 3]
            manifest["us_roads_full"].append({
                "id": f"US_{city}", "reg": city, "dir": full_dir, "queries": qpath_t,
                "V": n, "E": len(tarcs), "M_list": mlist
            })
            if n > 2000:
                sub_dir = os.path.join(OUT, "us_roads", f"TNTP_{city}_sub1500")
                if not os.path.exists(os.path.join(sub_dir, "obj_0.gr")):
                    sn, sedges = bfs_connected_subgraph(n, arcs_base, full_extra, 1500, seed=2200 + idx)
                    for m in range(6):
                        write_gr(os.path.join(sub_dir, f"obj_{m}.gr"), sn, [(u, v, cs[m]) for u, v, cs in sedges])
                    sqs = pick_stratified_queries(sn, [(u, v, cs[0]) for u, v, cs in sedges], 2, seed=2300 + idx)
                    write_queries_csv(os.path.join(sub_dir, "queries.csv"), sqs)
                manifest["us_roads_sub"].append({
                    "id": f"US_{city}_sub1500", "reg": city, "dir": sub_dir,
                    "queries": os.path.join(sub_dir, "queries.csv"),
                    "M_list": [4, 5, 6]
                })

    # 2. Multi-Size Synthetic Correlated Grids across M=2..6 and rho={0.0, -0.3, -0.6}
    grid_specs = {
        2: [(25, 25), (50, 50), (100, 100), (200, 200)],
        3: [(15, 15), (25, 25), (40, 40)],
        4: [(8, 8), (12, 12), (16, 16)],
        5: [(6, 6), (8, 8), (10, 10)],
        6: [(6, 6), (8, 8), (10, 10)],
    }
    for M, sizes in grid_specs.items():
        for (rows, cols) in sizes:
            for rho in (0.0, -0.3, -0.6):
                gid = f"grid_{rows}x{cols}_M{M}_rho{rho}"
                gdir = os.path.join(OUT, "grids", gid)
                qpath, _ = gen_correlated_grid(gdir, rows, cols, M, rho, seed=500 + rows * 7 + M * 13 + int(abs(rho) * 100))
                manifest["grids"].append({
                    "id": gid, "dir": gdir, "queries": qpath, "M": M,
                    "size": f"{rows}x{cols}", "rho": rho
                })

    # 3. MovingAI Multi-Size Grids (extract per-archive idempotently, select across ALL 5 archetypes)
    mai_dir = os.path.join(EXT, "movingai")
    if os.path.exists(mai_dir):
        for fn in os.listdir(mai_dir):
            if fn.endswith(".zip"):
                cat_dir = os.path.join(mai_dir, fn.replace(".zip", ""))
                if not os.path.exists(cat_dir):
                    os.makedirs(cat_dir, exist_ok=True)
                    with zipfile.ZipFile(os.path.join(mai_dir, fn), "r") as zf:
                        zf.extractall(cat_dir)
    by_arch = collections.defaultdict(list)
    for root, _, files in os.walk(mai_dir):
        for fn in sorted(files):
            if not fn.endswith(".map"):
                continue
            bn = fn.replace(".map", "")
            lp = os.path.join(root, fn).lower()
            if "street" in lp or "berlin" in bn.lower() or "boston" in bn.lower() or "london" in bn.lower() or "paris" in bn.lower():
                arch = "city"
            elif "dao" in lp or "brc" in bn.lower() or "lak" in bn.lower() or "den" in bn.lower() or "ost" in bn.lower():
                arch = "dao"
            elif "maze" in lp or "maze" in bn.lower():
                arch = "maze"
            elif "room" in lp or "room" in bn.lower():
                arch = "room"
            elif "random" in lp or "random" in bn.lower():
                arch = "random"
            else:
                continue
            by_arch[arch].append((arch, bn, os.path.join(root, fn)))

    chosen_mai = []
    # Guaranteed >= 1 per present archetype + 2nd varied-size sample for rich coverage
    for arch in ("city", "dao", "maze", "room", "random"):
        cand = by_arch.get(arch, [])
        if not cand:
            continue
        chosen_mai.append(cand[0])
        if len(cand) > 3:
            chosen_mai.append(cand[len(cand) // 2])

    for i, (arch, bn, mp) in enumerate(chosen_mai):
        cap = 128 if (i % 2 == 1 and arch in ("city", "random")) else 80
        mdir = os.path.join(OUT, "movingai", f"{arch}_{bn}")
        n, nq, qpath = convert_movingai_map(mp, mdir, seed=700 + i, max_dim_cap=cap)
        if n > 0 and nq > 0:
            manifest["movingai"].append({
                "id": f"MAI_{arch}_{bn}", "arch": arch, "dir": mdir, "queries": qpath,
                "V": n, "M_list": [2, 3, 4] if n <= 4096 else [2, 3]
            })

    # 4. Robotics: Panda 8D + Technion Robotics + 3D-UAV
    panda_src = os.path.join(REPO, "scratchpad", "maps", "panda_8d")
    if os.path.exists(os.path.join(panda_src, "graph_c1.gr")):
        panda_q_src = os.path.join(panda_src, "query_data", "queries.csv")
        panda_q_out = os.path.join(OUT, "robotics", "panda_queries_8.csv")
        qs = []
        if os.path.exists(panda_q_src):
            with open(panda_q_src, "r", encoding="utf-8") as f:
                for idx, row in enumerate(csv.DictReader(f)):
                    if idx >= 6:
                        break
                    tier = "short" if idx < 2 else ("medium" if idx < 4 else "long")
                    qs.append((row["query_id"], int(row["source"]), int(row["target"]), tier))
        write_queries_csv(panda_q_out, qs)
        manifest["robotics"].append({
            "id": "Panda_8DOF_RRG", "dir": panda_src, "queries": panda_q_out,
            "M_list": [2, 3, 4, 5, 6]
        })

    for tag, nx, ny, nz, ml in (("uav_10x10x5", 10, 10, 5, [2, 3, 4, 5, 6]), ("uav_16x16x6", 16, 16, 6, [2, 3])):
        udir = os.path.join(OUT, "robotics", tag)
        un, uq = gen_uav_3d(udir, nx, ny, nz, seed=800 + nx)
        manifest["robotics"].append({
            "id": f"Robotics_{tag}", "dir": udir, "queries": uq, "V": un, "M_list": ml
        })

    # 5. Synthetic Networks: NetMaker-10k + Multi-size RGG
    nm_src = os.path.join(REPO, "scratchpad", "maps", "netmaker_10k")
    if os.path.exists(os.path.join(nm_src, "G01", "graph_c1.gr")):
        nm_q_src = os.path.join(nm_src, "queries.csv")
        nm_q_out = os.path.join(OUT, "networks", "netmaker_queries_6.csv")
        qs = []
        if os.path.exists(nm_q_src):
            with open(nm_q_src, "r", encoding="utf-8") as f:
                for idx, row in enumerate(csv.DictReader(f)):
                    if idx >= 6:
                        break
                    s = int(row.get("source", row.get("start", 1)))
                    g = int(row.get("target", row.get("goal", 100)))
                    qs.append((f"nm_{idx+1}", s, g, "std"))
        write_queries_csv(nm_q_out, qs)
        manifest["networks"].append({
            "id": "NetMaker_10k_G01", "dir": os.path.join(nm_src, "G01"),
            "queries": nm_q_out, "M_list": [2, 3]
        })

    for rn, rad, ml in ((500, 0.14, [2, 3]), (2000, 0.08, [2, 3]), (120, 0.28, [4, 5, 6])):
        rdir = os.path.join(OUT, "networks", f"rgg_n{rn}")
        _, rq = gen_rgg(rdir, rn, rad, 6, seed=900 + rn)
        manifest["networks"].append({
            "id": f"RGG_n{rn}", "dir": rdir, "queries": rq, "M_list": ml
        })

    mpath = os.path.join(OUT, "manifest.json")
    with open(mpath, "w", encoding="utf-8") as f:
        json.dump(manifest, f, indent=2)

    print(
        f"[PLAYGROUNDS] us_full={len(manifest['us_roads_full'])} "
        f"us_sub={len(manifest['us_roads_sub'])} grids={len(manifest['grids'])} "
        f"movingai={len(manifest['movingai'])} robotics={len(manifest['robotics'])} "
        f"networks={len(manifest['networks'])}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

#!/usr/bin/env python3
"""
Generate Prof. Ariel Felner's concise MVH Cardinality Scaling Summary Tables
and Cross-Domain "Does MVH Have Value? When & How" Synthesis + Matplotlib Plots.

Requested columns:
  max heuristics num | avg num | expanded nodes | times | constant time per node |
  pareto size | how many dominance checks | baseline algorithm
Plus build time & paired query counts, strictly excluding EAGER_MVH.
"""
import argparse
import csv
import os
import statistics
from collections import defaultdict

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    HAS_MPL = True
except Exception:
    HAS_MPL = False

STD_K_RUNGS = [1, 2, 4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048, 4096, 8192]


def size_bucket(row: dict) -> str:
    dom = row["domain"]
    mid = row["map_id"]
    if dom == "Grids":
        for p in mid.split("_"):
            if "x" in p:
                return f"Grid_{p}"
        return mid
    if dom == "US_Roads":
        if "_full" in mid:
            return "US_Roads_Large_DIMACS"
        if "sub5k" in mid:
            return "US_Roads_Sub5k"
        if "sub1500" in mid:
            return "US_Roads_Sub1500"
        return "US_Roads_Cities_TNTP"
    return dom


def eff_k(row: dict) -> int:
    kc = int(row["k_cap"])
    if kc == 0:
        return 10**9
    return kc


def build_query_lookup(rows_list):
    """Map query key -> sorted list of non-timeout rows + max_k check."""
    by_q = defaultdict(list)
    had_timeout = set()
    for r in rows_list:
        qk = (r["map_id"], r["query_id"])
        if int(r["timeout"]) != 0 or r["bit_status"] != "BIT-OK":
            had_timeout.add(qk)
        else:
            by_q[qk].append(r)
    clean = {}
    for qk, lst in by_q.items():
        if qk in had_timeout:
            continue
        lst.sort(key=eff_k)
        # Ensure query completed up to its unbounded or highest tested rung
        clean[qk] = lst
    return clean


def lookup_at_rung(q_rows, target_k: int):
    """Exact row at target_k, or carry forward saturated unbounded row if query already reached its max_k."""
    for r in q_rows:
        if eff_k(r) == target_k:
            return r
    # Carry forward saturated final row only when query already plateaued below target_k
    last = q_rows[-1]
    if eff_k(last) >= 10**9 or int(last["max_k_actual"]) <= target_k or target_k >= 10**9:
        return last
    return None


def summarize_paired_rows(rows_for_rungs, solver_name: str, k_label: str, total_q_pool: int) -> dict:
    n = len(rows_for_rungs)
    avg_k = statistics.mean(float(r["avg_k_visited"]) for r in rows_for_rungs)
    avg_exp = statistics.mean(float(r["expansions"]) for r in rows_for_rungs)
    avg_ms = statistics.mean(float(r["search_time_ms"]) for r in rows_for_rungs)
    avg_us = (avg_ms * 1000.0 / avg_exp) if avg_exp > 0 else 0.0
    avg_ps = statistics.mean(float(r["pareto_size"]) for r in rows_for_rungs)
    avg_loc = statistics.mean(float(r["cmpchk"]) + float(r["cmp_full"]) for r in rows_for_rungs)
    avg_ch = statistics.mean(float(r["cmp_chooseh"]) for r in rows_for_rungs)
    avg_tot_dom = statistics.mean(float(r["total_dom_checks"]) for r in rows_for_rungs)
    avg_build = statistics.mean(float(r["build_time_ms"]) for r in rows_for_rungs)
    return {
        "k_label": k_label,
        "avg_k": avg_k,
        "avg_exp": avg_exp,
        "avg_ms": avg_ms,
        "avg_us": avg_us,
        "avg_ps": avg_ps,
        "avg_tot_dom": avg_tot_dom,
        "avg_loc": avg_loc,
        "avg_ch": avg_ch,
        "solver": solver_name,
        "avg_build": avg_build,
        "solved": f"{n}/{total_q_pool}",
    }


def format_ariel_header():
    return [
        "| max heuristics num | avg num | expanded nodes | times | constant time per node | pareto size | how many dominance checks | baseline algorithm |",
        "| :---: | :---: | ---: | ---: | ---: | ---: | ---: | :--- |",
    ]


def format_ariel_md_row(s: dict) -> str:
    return (
        f"| {s['k_label']} | {s['avg_k']:.2f} | {s['avg_exp']:,.1f} | {s['avg_ms']:.2f} ms | {s['avg_us']:.2f} us | "
        f"{s['avg_ps']:.1f} | {s['avg_tot_dom']:,.0f} | `{s['solver']}` |"
    )


def compute_group_tables(rows_subset, M: int, hf: str, global_svh_rows, prefer_solvers):
    """Compute strictly paired K-ladder summary rows across prefer_solvers."""
    by_solv = defaultdict(list)
    all_qs = set()
    for r in rows_subset:
        all_qs.add((r["map_id"], r["query_id"]))
        by_solv[r["solver"]].append(r)
    for r in global_svh_rows:
        if (r["map_id"], r["query_id"]) in all_qs:
            by_solv[r["solver"]].append(r)

    q_maps = {}
    for solv in prefer_solvers:
        if solv in by_solv:
            qm = build_query_lookup(by_solv[solv])
            if qm:
                q_maps[solv] = qm

    if not q_maps:
        return [], 0, []

    # Strictly paired query intersection across all core solvers present (at least the primary solvers)
    core_solvers = [s for s in prefer_solvers if s in q_maps and s not in ("BOBA_1C", "BOBA_MVH_1C", "BOA_FAST", "BOBA_2C")]
    if M == 2 and all(s in q_maps for s in ("BOA_FAST", "BOBA_2C", "L_BOA_MVH", "BOBA_MVH_2C")):
        pair_solvers = ["BOA_FAST", "BOBA_2C", "L_BOA_MVH", "BOBA_MVH_2C"]
    elif M >= 3 and "FAST3" in q_maps:
        pair_solvers = ["FAST3"] + (["FAST3_HKDT"] if "FAST3_HKDT" in q_maps else [])
    else:
        pair_solvers = core_solvers if core_solvers else list(q_maps.keys())

    common_qs = set.intersection(*(set(q_maps[s].keys()) for s in pair_solvers)) if pair_solvers else set()
    if not common_qs:
        return [], len(all_qs), []

    # Determine effective K rungs covered in this group
    max_k_obs = 1
    for s in pair_solvers:
        for qk in common_qs:
            for r in q_maps[s][qk]:
                max_k_obs = max(max_k_obs, int(r["max_k_actual"]))
    rungs = [k for k in STD_K_RUNGS if k == 1 or (k // 2) < max_k_obs]
    # Add final unbounded saturation row ("inf") if any query ran beyond top finite rung or tested K=0
    show_rungs = [(k, str(k)) for k in rungs]
    if max_k_obs >= 2:
        show_rungs.append((10**9, f"max ({max_k_obs})"))

    out_rows = []
    # 1) Pure SVH baselines first (for M=2)
    for sv in ("BOA_FAST", "BOBA_2C", "BOBA_1C"):
        if sv not in q_maps:
            continue
        use_qs = common_qs if common_qs.issubset(q_maps[sv].keys()) else set(q_maps[sv].keys())
        sv_rows = [q_maps[sv][qk][0] for qk in sorted(use_qs)]
        if sv_rows:
            out_rows.append((sv, 0, summarize_paired_rows(sv_rows, sv, "1 (SVH)", len(all_qs))))

    # 2) MVH solvers across K rungs
    mvh_solvers = [s for s in prefer_solvers if s in q_maps and s not in ("BOA_FAST", "BOBA_2C", "BOBA_1C")]
    for solv in mvh_solvers:
        # Use paired common_qs when possible (strict parity!), else own solved set if e.g. BOBA_MVH_1C only ran small maps
        if solv in pair_solvers:
            use_qs = sorted(common_qs)
        else:
            inter = common_qs & set(q_maps[solv].keys())
            use_qs = sorted(inter) if inter else sorted(q_maps[solv].keys())
        if not use_qs:
            continue
        prev_vec = None
        for k_val, k_lbl in show_rungs:
            matched = []
            for qk in use_qs:
                r = lookup_at_rung(q_maps[solv][qk], k_val)
                if r is not None:
                    matched.append(r)
            if len(matched) != len(use_qs):
                continue
            sdict = summarize_paired_rows(matched, solv, k_lbl, len(all_qs))
            # Skip duplicate trailing carry-forward row if identical avg_k and avg_exp to previous rung (unless final max row)
            sig = (round(sdict["avg_k"], 2), round(sdict["avg_exp"], 1))
            if prev_vec == sig and "max" not in k_lbl:
                continue
            prev_vec = sig
            out_rows.append((solv, k_val, sdict))

    return out_rows, len(all_qs), pair_solvers


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-csv", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    if not os.path.exists(args.raw_csv):
        print(f"[WARN] Missing {args.raw_csv}")
        return 1

    with open(args.raw_csv, "r", encoding="utf-8") as f:
        raw_all = list(csv.DictReader(f))
    if not raw_all:
        print("[WARN] Empty raw CSV")
        return 1

    # Strictly filter out EAGER_MVH per user mandate
    raw = [r for r in raw_all if r["solver"] != "EAGER_MVH"]
    os.makedirs(args.out_dir, exist_ok=True)
    plot_dir = os.path.join(args.out_dir, "scaling_plots")
    os.makedirs(plot_dir, exist_ok=True)

    svh_by_m = defaultdict(list)
    svh_by_group = defaultdict(list)
    by_m_hf = defaultdict(list)
    groups = defaultdict(list)

    for r in raw:
        M = int(r["M"])
        hf = r["heuristic_family"]
        gb = size_bucket(r)
        if hf == "svh":
            svh_by_m[M].append(r)
            svh_by_group[(r["domain"], gb, M)].append(r)
        else:
            by_m_hf[(M, hf)].append(r)
            groups[(r["domain"], gb, M, hf)].append(r)

    md_lines = [
        "# Multi-Playground MVH Cardinality Scaling Tables (Prof. Ariel Felner)",
        "",
    ]
    ariel_csv_rows = []
    plot_cache = {}

    for (M, hf) in sorted(by_m_hf.keys()):
        prefer = ["BOA_FAST", "BOBA_2C", "BOBA_MVH_2C", "L_BOA_MVH"] if M == 2 else ["FAST3", "FAST3_HKDT"]
        trows, total_q, _ = compute_group_tables(by_m_hf[(M, hf)], M, hf, svh_by_m.get(M, []), prefer)
        if not trows:
            continue
        plot_cache[(M, hf)] = trows
        md_lines.append(f"### $M = {M}$ | `{hf.upper()}`")
        md_lines.append("")
        md_lines.extend(format_ariel_header())
        for solv, kval, sdict in trows:
            md_lines.append(format_ariel_md_row(sdict))
            ariel_csv_rows.append({
                "M": M,
                "heuristic_family": hf,
                "max heuristics num": sdict["k_label"],
                "avg num": round(sdict["avg_k"], 3),
                "expanded nodes": round(sdict["avg_exp"], 2),
                "times": round(sdict["avg_ms"], 4),
                "constant time per node": round(sdict["avg_us"], 4),
                "pareto size": round(sdict["avg_ps"], 2),
                "how many dominance checks": round(sdict["avg_tot_dom"], 1),
                "baseline algorithm": sdict["solver"],
            })
        md_lines.append("")

    # ------------------------------------------------------------------
    # SECTION 2: Executive Cross-Playground Synthesis ("Does MVH Have Value?")
    # ------------------------------------------------------------------
    synth_rows = []
    appendix_sections = []

    for (dom, gb, M, hf) in sorted(groups.keys(), key=lambda x: (x[2], x[0], x[1], x[3])):
        prefer = ["BOA_FAST", "BOBA_2C", "BOBA_1C", "BOBA_MVH_2C", "L_BOA_MVH", "BOBA_MVH_1C"] if M == 2 else ["FAST3", "FAST3_HKDT"]
        trows, total_q, _ = compute_group_tables(groups[(dom, gb, M, hf)], M, hf, svh_by_group.get((dom, gb, M), []), prefer)
        if not trows:
            continue

        # Save appendix rows for CSV + markdown
        sec = [f"### {gb} | $M = {M}$ | Heuristic: `{hf.upper()}` (Total Queries: {total_q})", ""]
        sec.extend(format_ariel_header())
        by_solv_pts = defaultdict(list)
        for solv, kval, sdict in trows:
            sec.append(format_ariel_md_row(sdict))
            if solv not in ("BOA_FAST", "BOBA_1C", "BOBA_2C"):
                by_solv_pts[solv].append((kval, sdict))
        sec.append("")
        appendix_sections.extend(sec)

        # Pick fastest overall MVH solver curve for this group
        cand_solvs = [s for s in (("BOBA_MVH_2C", "L_BOA_MVH") if M == 2 else ("FAST3", "FAST3_HKDT")) if s in by_solv_pts and len(by_solv_pts[s]) >= 2]
        if not cand_solvs:
            continue
        best_solv = min(cand_solvs, key=lambda s: min(pt[1]["avg_ms"] for pt in by_solv_pts[s]))
        pts = sorted(by_solv_pts[best_solv], key=lambda x: x[0])
        k1 = pts[0][1]
        best_pt = min(pts, key=lambda x: x[1]["avg_ms"])
        min_exp = min(pts, key=lambda x: x[1]["avg_exp"])
        red_pct = (1.0 - min_exp[1]["avg_exp"] / k1["avg_exp"]) * 100.0 if k1["avg_exp"] > 0 else 0.0
        spd = k1["avg_ms"] / best_pt[1]["avg_ms"] if best_pt[1]["avg_ms"] > 0 else 1.0
        k_break = "None (monotone)"
        for kv, sd in pts:
            if kv > best_pt[0] and sd["avg_ms"] > k1["avg_ms"]:
                k_break = sd["k_label"]
                break
        synth_rows.append(
            f"| {gb} | {M} | `{hf.upper()}` | `{best_solv}` | **{best_pt[1]['k_label']}** | "
            f"{red_pct:.1f}% | **{spd:.2f}x** | {k1['avg_us']:.2f} $\\to$ {best_pt[1]['avg_us']:.2f} $\\to$ {pts[-1][1]['avg_us']:.2f} | "
            f"{k_break} | {pts[-1][1]['k_label']} | {k1['solved']} |"
        )

    with open(os.path.join(args.out_dir, "summary_tables_ariel.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md_lines) + "\n")

    if ariel_csv_rows:
        with open(os.path.join(args.out_dir, "summary_tables_ariel.csv"), "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(ariel_csv_rows[0].keys()))
            w.writeheader()
            w.writerows(ariel_csv_rows)

    # ------------------------------------------------------------------
    # Plots (strictly NO EAGER_MVH)
    # ------------------------------------------------------------------
    if HAS_MPL and plot_cache:
        for M_val in sorted({m for (m, _) in plot_cache.keys()}):
            fig, axes = plt.subplots(1, 3, figsize=(16, 4.8))
            plotted = False
            for hf in ("apex", "dh"):
                trows = plot_cache.get((M_val, hf), [])
                if not trows:
                    continue
                target_solvs = ("BOBA_MVH_2C", "L_BOA_MVH") if M_val == 2 else ("FAST3", "FAST3_HKDT")
                for solv in target_solvs:
                    pts = [(kval, sd) for (s, kval, sd) in trows if s == solv and kval < 10**9]
                    if not pts:
                        continue
                    pts.sort(key=lambda x: x[0])
                    ks = [p[0] for p in pts]
                    exps = [p[1]["avg_exp"] for p in pts]
                    tms = [p[1]["avg_ms"] for p in pts]
                    uss = [p[1]["avg_us"] for p in pts]
                    lbl = f"{hf.upper()}-{solv}"
                    ls = "-" if hf == "apex" else "--"
                    axes[0].plot(ks, exps, marker="o", linestyle=ls, label=lbl)
                    axes[1].plot(ks, tms, marker="o", linestyle=ls, label=lbl)
                    axes[2].plot(ks, uss, marker="o", linestyle=ls, label=lbl)
                    plotted = True

                # Reference SVH lines at M=2 (plot once from APEX table since SVH is shared)
                if M_val == 2 and hf == "apex":
                    for sv, col in (("BOA_FAST", "black"), ("BOBA_2C", "dimgray")):
                        srows = [sd for (s, _, sd) in trows if s == sv]
                        if srows:
                            axes[0].axhline(srows[0]["avg_exp"], linestyle=":", color=col, linewidth=1.4, label=f"SVH {sv}")
                            axes[1].axhline(srows[0]["avg_ms"], linestyle=":", color=col, linewidth=1.4, label=f"SVH {sv}")
                            axes[2].axhline(srows[0]["avg_us"], linestyle=":", color=col, linewidth=1.4, label=f"SVH {sv}")

            if not plotted:
                plt.close(fig)
                continue
            for ax, title, yl in (
                (axes[0], f"M={M_val}: Avg Expanded Nodes vs K", "Avg Expanded Nodes"),
                (axes[1], f"M={M_val}: Avg Search Time (ms) vs K", "Avg Search Time (ms)"),
                (axes[2], f"M={M_val}: Constant Time per Node (us) vs K", "us / Expanded Node"),
            ):
                ax.set_xscale("log", base=2)
                ax.set_xlabel("Max Heuristics (K)")
                ax.set_ylabel(yl)
                ax.set_title(title)
                ax.grid(True, alpha=0.3)
                ax.legend(fontsize=8)
            fig.tight_layout()
            fig.savefig(os.path.join(plot_dir, f"scaling_M{M_val}.png"), dpi=140)
            plt.close(fig)

    print(f"[SUMMARY] Wrote {len(ariel_csv_rows)} summary rows & {len(synth_rows)} executive synthesis rows to {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

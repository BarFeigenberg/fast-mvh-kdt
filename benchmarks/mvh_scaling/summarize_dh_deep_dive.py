#!/usr/bin/env python3
"""
Summarizer & Plotter for the FAST-MO-DH V4 Deep-Dive Queue:
  Exp 1: V3 (fps_sum, L=6, eps=0.05, reps=D+1) vs V4 (mo_fps, L=16/32, eps=0/0.01, reps=2D+2)
  Exp 2: Eager DH vs Lazy On-Demand DH vs APEX vs SVH (M=2, 3, 4 + % states evaluated)
  Exp 3: Multi-Query Amortization (50-100 queries/map, Offline + Q*Online vs APEX & SVH)

Strictly excludes EAGER_MVH and verifies 0 SHA-256 bit mismatches.
"""
import argparse
import csv
import math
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


def load_csv(path: str) -> list[dict]:
    if not os.path.exists(path) or os.path.getsize(path) == 0:
        return []
    with open(path, "r", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r.get("solver") != "EAGER_MVH"]
    return rows


def eff_k(r: dict) -> int:
    k = int(r["k_cap"])
    return 10**9 if k == 0 else k


def is_ok(r: dict) -> bool:
    return int(r.get("timeout", 0)) == 0 and r.get("bit_status") == "BIT-OK"


def best_row_for_query(q_rows: list[dict], exclude_k1: bool = False):
    cands = [r for r in q_rows if is_ok(r) and (not exclude_k1 or int(r["k_cap"]) != 1)]
    if not cands:
        return None
    return min(cands, key=lambda r: float(r["search_time_ms"]))


def summarize_exp1(exp1_rows: list[dict], out_md: list[str], sum_csv_rows: list[dict], out_dir: str):
    if not exp1_rows:
        return
    out_md.append("## Experiment 1: Legacy DH (V3) vs. Multi-Objective DH (V4) Ablation\n")
    out_md.append("Compares **`V3_legacy`** (`fps_sum`, $L=6$, top-$3$, $\\varepsilon_L=0.05$, reps=$D+1$) against **`V4_L16`** (`mo_fps`, $L=16$, top-$6$, tight $\\varepsilon_L$, knee reps=$\\max(8,2D+2)$) and **`V4_L32`** ($L=32$, top-$8$, `dh_lazy`). All comparisons use strictly paired common-solved query sets.\n")

    # Organize by (config, heuristic_family, domain, M, map_id, query_id, solver)
    # Pick primary solver per M: M=2 -> L_BOA_MVH (plus BOBA_MVH_2C separately), M=3 -> FAST3 / FAST3_HKDT
    by_q = defaultdict(list)
    for r in exp1_rows:
        if r["heuristic_family"] not in ("dh", "dh_lazy", "apex"):
            continue
        if r["solver"] in ("BOA_FAST", "BOBA_1C", "BOBA_2C"):
            continue
        key = (r["config"], r["heuristic_family"], r["domain"], int(r["M"]), r["map_id"], r["query_id"], r["solver"])
        if is_ok(r):
            by_q[key].append(r)

    for key in by_q:
        by_q[key].sort(key=eff_k)

    # Compare V3_legacy (dh), V4_L16 (dh), V4_L16 (dh_lazy), V4_L32 (dh_lazy), and Reference APEX (V3_legacy batch)
    target_configs = [
        ("V3_legacy", "dh"),
        ("V4_L16", "dh"),
        ("V4_L16", "dh_lazy"),
        ("V4_L32", "dh_lazy"),
        ("V3_legacy", "apex"),
    ]

    # Group by (domain, M, solver)
    dom_m_sol = sorted({(r["domain"], int(r["M"]), r["solver"]) for r in exp1_rows if r["solver"] not in ("BOA_FAST", "BOBA_1C", "BOBA_2C")})

    out_md.append("### 1A. Paired V3 vs. V4 (`L=16`) Head-to-Head Across All Tested Maps\n")
    out_md.append("| Domain | $M$ | Solver | Config / Family | Avg $|H(s)|$ | Max $K$ | $K=1$ Exp | Best MVH Exp (Reduct) | Optimal $K^*$ | Search Time ($K=1 \\to K^*$, Speedup) | Paired |")
    out_md.append("| :--- | :---: | :--- | :--- | :---: | :---: | ---: | :---: | :---: | :---: | :---: |")

    plot_data = defaultdict(dict)  # (domain, M) -> label -> (avg_h, exp_reduct_pct, speedup)

    for dom, M, sol in dom_m_sol:
        # Pair on common (map_id, query_id) across V3_legacy dh, V4_L16 dh, V4_L16 dh_lazy
        core_cfgs = [("V3_legacy", "dh"), ("V4_L16", "dh"), ("V4_L16", "dh_lazy")]
        q_sets = []
        for cfg, hf in core_cfgs:
            qs = {(m_id, q_id) for (c, h, d, m, m_id, q_id, s), lst in by_q.items()
                  if c == cfg and h == hf and d == dom and m == M and s == sol and len(lst) >= 2}
            if qs:
                q_sets.append(qs)
        if not q_sets:
            continue
        common_qs = set.intersection(*q_sets)
        if not common_qs:
            continue

        # Show V3_legacy, V4_L16 (dh & dh_lazy), optional V4_L32 (if same common_qs), and apex (if same)
        show_cfgs = list(core_cfgs)
        for opt_cfg in [("V4_L32", "dh_lazy"), ("V3_legacy", "apex")]:
            opt_qs = {(m_id, q_id) for (c, h, d, m, m_id, q_id, s), lst in by_q.items()
                      if c == opt_cfg[0] and h == opt_cfg[1] and d == dom and m == M and s == sol and len(lst) >= 2}
            if common_qs.issubset(opt_qs):
                show_cfgs.append(opt_cfg)

        for cfg, hf in show_cfgs:
            k1_rows = []
            max_rows = []
            best_by_k = defaultdict(list)
            for mid, qid in sorted(common_qs):
                lst = by_q[(cfg, hf, dom, M, mid, qid, sol)]
                r1 = [x for x in lst if int(x["k_cap"]) == 1]
                if not r1:
                    continue
                k1_rows.append(r1[0])
                max_rows.append(lst[-1])
                for rung in [1, 4, 8, 16, 32, 64, 128, 10**9]:
                    # exact or saturated carry-forward
                    match = [x for x in lst if eff_k(x) == rung]
                    if match:
                        best_by_k[rung].append(match[0])
                    else:
                        last = lst[-1]
                        if eff_k(last) >= 10**9 or int(last["max_k_actual"]) <= rung or rung >= 10**9:
                            best_by_k[rung].append(last)

            if not k1_rows:
                continue
            valid_rungs = [rg for rg, rl in best_by_k.items() if len(rl) == len(k1_rows)]
            if not valid_rungs:
                continue
            best_rg = min(valid_rungs, key=lambda rg: statistics.mean(float(x["search_time_ms"]) for x in best_by_k[rg]))
            k_star_lbl = f"max ({max(int(x['max_k_actual']) for x in max_rows)})" if best_rg >= 10**9 else str(best_rg)

            k1_exp = statistics.mean(float(x["expansions"]) for x in k1_rows)
            k1_ms = statistics.mean(float(x["search_time_ms"]) for x in k1_rows)
            best_exp = statistics.mean(float(x["expansions"]) for x in best_by_k[best_rg])
            best_ms = statistics.mean(float(x["search_time_ms"]) for x in best_by_k[best_rg])
            max_exp = statistics.mean(float(x["expansions"]) for x in max_rows)
            avg_h = statistics.mean(float(x["avg_k_visited"]) for x in max_rows)
            max_k = max(int(x["max_k_actual"]) for x in max_rows)
            reduct_pct = 100.0 * (k1_exp - max_exp) / k1_exp if k1_exp > 0 else 0.0
            sp = k1_ms / best_ms if best_ms > 0 else 1.0

            label = f"`{cfg}` `{hf}`"
            out_md.append(
                f"| {dom} | {M} | `{sol}` | {label} | {avg_h:.2f} | {max_k} | {k1_exp:,.1f} | "
                f"{max_exp:,.1f} (**{reduct_pct:.1f}%**) | **{k_star_lbl}** | {k1_ms:.2f} $\\to$ {best_ms:.2f} ms (**{sp:.2f}x**) | {len(k1_rows)} |"
            )
            sum_csv_rows.append({
                "experiment": "Exp1", "domain": dom, "M": M, "solver": sol, "label": f"{cfg}:{hf}",
                "avg_h": f"{avg_h:.3f}", "max_k": max_k, "k1_exp": f"{k1_exp:.1f}",
                "max_exp": f"{max_exp:.1f}", "exp_reduct_pct": f"{reduct_pct:.2f}",
                "k_star": k_star_lbl, "k1_ms": f"{k1_ms:.3f}", "best_ms": f"{best_ms:.3f}",
                "speedup": f"{sp:.3f}", "paired": len(k1_rows)
            })
            if sol in ("L_BOA_MVH", "FAST3"):
                plot_data[(dom, M)][f"{cfg}:{hf}"] = (avg_h, reduct_pct, sp)
        out_md.append("")

    # Table 1B: Focused V4_L16 vs V4_L32 paired on subsets where V4_L32 ran
    l32_pairs = sorted({(d, m, s) for (c, h, d, m, mid, qid, s) in by_q if c == "V4_L32"})
    if l32_pairs:
        out_md.append("### 1B. `V4_L16` ($L=16$) vs. `V4_L32` ($L=32$) Scaling (`dh_lazy` Paired Subset)\n")
        out_md.append("| Domain | $M$ | Solver | Config | Avg $|H(s)|$ | Max $K$ | Max Exp. Reduct | Peak Speedup vs $K=1$ | Paired |")
        out_md.append("| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |")
        for dom, M, sol in l32_pairs:
            q16 = {(mid, qid) for (c, h, d, m, mid, qid, s), lst in by_q.items() if c == "V4_L16" and h == "dh_lazy" and d == dom and m == M and s == sol and len(lst) >= 2}
            q32 = {(mid, qid) for (c, h, d, m, mid, qid, s), lst in by_q.items() if c == "V4_L32" and h == "dh_lazy" and d == dom and m == M and s == sol and len(lst) >= 2}
            comm = q16 & q32
            if not comm:
                continue
            for cfg in ("V4_L16", "V4_L32"):
                k1r = [x for mid, qid in sorted(comm) for x in by_q[(cfg, "dh_lazy", dom, M, mid, qid, sol)] if int(x["k_cap"]) == 1]
                mxr = [by_q[(cfg, "dh_lazy", dom, M, mid, qid, sol)][-1] for mid, qid in sorted(comm)]
                if len(k1r) != len(comm):
                    continue
                k1e = statistics.mean(float(x["expansions"]) for x in k1r)
                mxe = statistics.mean(float(x["expansions"]) for x in mxr)
                k1t = statistics.mean(float(x["search_time_ms"]) for x in k1r)
                best_t = min(
                    statistics.mean(float(by_q[(cfg, "dh_lazy", dom, M, mid, qid, sol)][-1]["search_time_ms"]) for mid, qid in sorted(comm)),
                    k1t
                )
                # Compute min over shared rungs
                for rg in [1, 4, 8, 16, 32, 64, 128, 10**9]:
                    rl = []
                    for mid, qid in sorted(comm):
                        lst = by_q[(cfg, "dh_lazy", dom, M, mid, qid, sol)]
                        m = [x for x in lst if eff_k(x) == rg]
                        if m:
                            rl.append(m[0])
                        elif eff_k(lst[-1]) >= 10**9 or int(lst[-1]["max_k_actual"]) <= rg:
                            rl.append(lst[-1])
                    if len(rl) == len(comm):
                        mt = statistics.mean(float(x["search_time_ms"]) for x in rl)
                        if mt < best_t:
                            best_t = mt
                avg_h = statistics.mean(float(x["avg_k_visited"]) for x in mxr)
                mxk = max(int(x["max_k_actual"]) for x in mxr)
                red = 100.0 * (k1e - mxe) / k1e if k1e > 0 else 0.0
                out_md.append(f"| {dom} | {M} | `{sol}` | `{cfg}` | {avg_h:.2f} | {mxk} | {red:.1f}% | **{k1t/best_t:.2f}x** | {len(comm)} |")
        out_md.append("")

    if HAS_MPL and plot_data:
        keys = sorted(plot_data.keys())
        labels = [f"{d}\nM={m}" for d, m in keys]
        series = [
            ("V3_legacy:dh", "V3 Legacy (fps_sum L=6)", "#7f7f7f"),
            ("V4_L16:dh_lazy", "V4 Lazy (mo_fps L=16)", "#1f77b4"),
            ("V4_L32:dh_lazy", "V4 Lazy (mo_fps L=32)", "#2ca02c"),
            ("V3_legacy:apex", "APEX (Reference UB)", "#ff7f0e"),
        ]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(max(11, len(keys) * 1.6), 5.0))
        x = list(range(len(keys)))
        w = 0.20
        for si, (sk, sname, col) in enumerate(series):
            vals_h = [plot_data[k].get(sk, (0.0, 0.0, 1.0))[0] for k in keys]
            vals_r = [plot_data[k].get(sk, (0.0, 0.0, 1.0))[1] for k in keys]
            offs = [xi + (si - 1.5) * w for xi in x]
            ax1.bar(offs, vals_h, width=w, label=sname, color=col)
            ax2.bar(offs, vals_r, width=w, label=sname, color=col)
        ax1.set_xticks(x)
        ax1.set_xticklabels(labels, fontsize=9)
        ax1.set_ylabel("Avg |H(s)| on Visited States")
        ax1.set_title("Exp 1: Heuristic Pareto Diversity (V3 vs V4 vs APEX)")
        ax1.grid(True, axis="y", alpha=0.3)
        ax1.legend(fontsize=8)

        ax2.set_xticks(x)
        ax2.set_xticklabels(labels, fontsize=9)
        ax2.set_ylabel("Max Expansion Reduction (%)")
        ax2.set_title("Exp 1: Search Pruning Power (V3 vs V4 vs APEX)")
        ax2.grid(True, axis="y", alpha=0.3)
        ax2.legend(fontsize=8)

        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "dh_ablation_v3_vs_v4.png"), dpi=160)
        plt.close(fig)


def summarize_exp2(exp2_rows: list[dict], lazy_eval_rows: list[dict], out_md: list[str], sum_csv_rows: list[dict], out_dir: str):
    if not exp2_rows:
        return
    out_md.append("## Experiment 2: Eager `dh` vs. Lazy On-Demand `dh_lazy` vs. `APEX` vs. `SVH`\n")
    out_md.append("Measures per-query **online total time** (`Init/Materialization + Search`) and **% of graph states $|V|$ actually evaluated** on demand.\n")

    eval_map = {}
    for lr in lazy_eval_rows:
        if lr.get("exp") == "exp2":
            ek = (lr["map_id"], int(lr["M"]), lr["query_id"], lr["solver"], int(lr["k_cap"]))
            eval_map[ek] = lr

    by_q = defaultdict(list)
    svh_by_q = {}
    for r in exp2_rows:
        if not is_ok(r):
            continue
        if r["heuristic_family"] == "svh":
            svh_by_q[(r["domain"], int(r["M"]), r["map_id"], r["query_id"], r["solver"])] = r
        else:
            by_q[(r["heuristic_family"], r["domain"], int(r["M"]), r["map_id"], r["query_id"], r["solver"])].append(r)
    for k in by_q:
        by_q[k].sort(key=eff_k)

    # Pick representative primary solver per M: L_BOA_MVH / BOBA_MVH_2C at M=2, FAST3 at M>=3
    dom_m_sol = sorted({(r["domain"], int(r["M"]), r["solver"]) for r in exp2_rows if r["solver"] not in ("BOA_FAST", "BOBA_1C", "BOBA_2C")})

    out_md.append("| Domain | $M$ | Solver | Method | $K^*$ | Avg $|H|$ | Online Prep (ms) | Search Time (ms) | **Online Total (ms)** | States Eval (% of $|V|$) | Offline Bank (ms) | Paired |")
    out_md.append("| :--- | :---: | :--- | :--- | :---: | :---: | ---: | ---: | ---: | :---: | ---: | :---: |")

    plot_groups = defaultdict(dict)  # (dom, M) -> mode -> (prep, search, eval_pct)

    for dom, M, sol in dom_m_sol:
        q_sets = []
        for hf in ("apex", "dh", "dh_lazy"):
            qs = {(mid, qid) for (h, d, m, mid, qid, s), lst in by_q.items() if h == hf and d == dom and m == M and s == sol and len(lst) >= 1}
            if qs:
                q_sets.append(qs)
        if len(q_sets) < 2:
            continue
        comm = set.intersection(*q_sets)
        if not comm:
            continue

        # Estimate per-map offline_ms / Q cleanly from dh_lazy_eval or dh_lazy.build_time_ms
        # Note: in Exp2, dh and dh_lazy share the exact same offline bank build per map!
        # Let's compute both SVH (K=1) and each heuristic's best-K total online time!
        svh_preps, svh_searches = [], []
        for mid, qid in sorted(comm):
            # Best K=1 baseline
            if M == 2 and sol == "L_BOA_MVH" and ("Grids" in dom or (dom, M, mid, qid, "BOA_FAST") in svh_by_q):
                if (dom, M, mid, qid, "BOA_FAST") in svh_by_q:
                    sr = svh_by_q[(dom, M, mid, qid, "BOA_FAST")]
                    svh_preps.append(float(sr["init_time_ms"]))
                    svh_searches.append(float(sr["search_time_ms"]))
            elif M == 2 and sol == "BOBA_MVH_2C" and (dom, M, mid, qid, "BOBA_2C") in svh_by_q:
                sr = svh_by_q[(dom, M, mid, qid, "BOBA_2C")]
                svh_preps.append(float(sr["init_time_ms"]))
                svh_searches.append(float(sr["search_time_ms"]))
            else:
                k1s = [x for x in by_q[("dh_lazy", dom, M, mid, qid, sol)] if int(x["k_cap"]) == 1]
                if k1s:
                    svh_preps.append(float(k1s[0]["init_time_ms"]))
                    svh_searches.append(float(k1s[0]["search_time_ms"]))

        if len(svh_preps) == len(comm):
            sp_ms = statistics.mean(svh_preps)
            ss_ms = statistics.mean(svh_searches)
            out_md.append(f"| {dom} | {M} | `{sol}` | `SVH (K=1)` | 1 | 1.00 | {sp_ms:.2f} | {ss_ms:.2f} | **{sp_ms+ss_ms:.2f}** | N/A | 0.0 | {len(comm)} |")
            if sol in ("L_BOA_MVH", "FAST3"):
                plot_groups[(dom, M)]["SVH"] = (sp_ms, ss_ms, 0.0)

        for hf in ("apex", "dh", "dh_lazy"):
            q_for_hf = [by_q[(hf, dom, M, mid, qid, sol)] for mid, qid in sorted(comm)]
            # Find best shared K rung minimizing total online time = online_prep + search
            def row_online_prep(r, m_id, q_id):
                if hf == "apex":
                    return float(r["build_time_ms"])
                if hf == "dh_lazy":
                    return float(r["init_time_ms"])
                # For eager dh: subtract amortized offline bank time (= dh_lazy build_time_ms for same map/M/q/sol if available)
                dl_lst = by_q.get(("dh_lazy", dom, M, m_id, q_id, sol))
                amort_off = float(dl_lst[0]["build_time_ms"]) if dl_lst else 0.0
                return max(0.0, float(r["build_time_ms"]) - amort_off)

            best_rg = None
            best_tot = 1e30
            best_bundle = None
            for rg in [4, 8, 16, 32, 64, 128, 10**9]:
                rl = []
                for mid, qid in sorted(comm):
                    lst = by_q[(hf, dom, M, mid, qid, sol)]
                    m = [x for x in lst if eff_k(x) == rg]
                    if m:
                        rl.append((mid, qid, m[0]))
                    elif eff_k(lst[-1]) >= 10**9 or int(lst[-1]["max_k_actual"]) <= rg:
                        rl.append((mid, qid, lst[-1]))
                if len(rl) == len(comm):
                    preps = [row_online_prep(r, mid, qid) for mid, qid, r in rl]
                    searches = [float(r["search_time_ms"]) for _, _, r in rl]
                    tot = statistics.mean(p + s for p, s in zip(preps, searches))
                    if tot < best_tot:
                        best_tot = tot
                        best_rg = rg
                        best_bundle = (rl, preps, searches)

            if not best_bundle:
                continue
            rl, preps, searches = best_bundle
            k_lbl = f"max ({max(int(r['max_k_actual']) for _, _, r in rl)})" if best_rg >= 10**9 else str(best_rg)
            avg_h = statistics.mean(float(r["avg_k_visited"]) for _, _, r in rl)
            avg_prep = statistics.mean(preps)
            avg_src = statistics.mean(searches)
            off_list = []
            eval_pcts = []
            for mid, qid, r in rl:
                kc = int(r["k_cap"])
                ev = eval_map.get((mid, M, qid, sol, kc))
                if hf == "dh_lazy" and ev:
                    off_list.append(float(ev["offline_ms"]))
                    v_tot = max(1.0, float(ev["V"]))
                    # Report forward or primary direction % of graph touched
                    eval_f = float(ev["eval_f"]) if "eval_f" in ev else float(ev["eval_states"])
                    eval_pcts.append(100.0 * eval_f / v_tot)
                elif hf == "dh":
                    ev_any = next((v for (m0, mm, q0, s0, _), v in eval_map.items() if m0 == mid and mm == M), None)
                    if ev_any:
                        off_list.append(float(ev_any["offline_ms"]))
            off_ms = statistics.mean(off_list) if off_list else 0.0
            eval_str = f"{statistics.mean(eval_pcts):.1f}%" if eval_pcts else ("~100% corridor" if hf == "dh" else "corridor")
            out_md.append(
                f"| {dom} | {M} | `{sol}` | `{hf}` | **{k_lbl}** | {avg_h:.2f} | {avg_prep:.2f} | {avg_src:.2f} | "
                f"**{avg_prep+avg_src:.2f}** | {eval_str} | {off_ms:.1f} | {len(comm)} |"
            )
            sum_csv_rows.append({
                "experiment": "Exp2", "domain": dom, "M": M, "solver": sol, "label": hf,
                "k_star": k_lbl, "avg_h": f"{avg_h:.3f}", "online_prep_ms": f"{avg_prep:.3f}",
                "search_ms": f"{avg_src:.3f}", "online_total_ms": f"{avg_prep+avg_src:.3f}",
                "eval_pct": f"{statistics.mean(eval_pcts):.2f}" if eval_pcts else "",
                "offline_ms": f"{off_ms:.1f}", "paired": len(comm)
            })
            if sol in ("L_BOA_MVH", "FAST3"):
                plot_groups[(dom, M)][hf] = (avg_prep, avg_src, statistics.mean(eval_pcts) if eval_pcts else 100.0)
        out_md.append("")

    if HAS_MPL and plot_groups:
        keys = sorted(plot_groups.keys())
        labels = [f"{d}\nM={m}" for d, m in keys]
        modes = [("SVH", "SVH (K=1)", "#7f7f7f"), ("apex", "APEX (per-query)", "#ff7f0e"), ("dh", "DH Eager", "#9467bd"), ("dh_lazy", "DH Lazy V4", "#2ca02c")]
        fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(max(11, len(keys) * 1.5), 5.0))
        x = list(range(len(keys)))
        w = 0.20
        for mi, (mk, mname, col) in enumerate(modes):
            preps = [plot_groups[k].get(mk, (0.0, 0.0, 0.0))[0] for k in keys]
            srcs = [plot_groups[k].get(mk, (0.0, 0.0, 0.0))[1] for k in keys]
            tots = [p + s for p, s in zip(preps, srcs)]
            offs = [xi + (mi - 1.5) * w for xi in x]
            ax1.bar(offs, tots, width=w, label=mname, color=col)
            if mk == "dh_lazy":
                evp = [plot_groups[k].get(mk, (0.0, 0.0, 0.0))[2] for k in keys]
                ax2.bar(x, evp, width=0.5, color="#2ca02c", label="dh_lazy (% of V evaluated)")
        ax1.set_xticks(x)
        ax1.set_xticklabels(labels, fontsize=8)
        ax1.set_yscale("log")
        ax1.set_ylabel("Online Total Time per Query (ms, log)")
        ax1.set_title("Exp 2: Per-Query Online Time (Prep + Search)")
        ax1.grid(True, axis="y", alpha=0.3)
        ax1.legend(fontsize=8)

        ax2.axhline(100.0, color="#9467bd", linestyle="--", label="Eager Full-Corridor Baseline")
        ax2.set_xticks(x)
        ax2.set_xticklabels(labels, fontsize=8)
        ax2.set_ylabel("% Graph Vertices Evaluated On-Demand")
        ax2.set_title("Exp 2: Lazy DH State-Evaluation Savings")
        ax2.grid(True, axis="y", alpha=0.3)
        ax2.legend(fontsize=8)

        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "dh_eager_vs_lazy.png"), dpi=160)
        plt.close(fig)


def summarize_exp3(exp3_rows: list[dict], lazy_eval_rows: list[dict], out_md: list[str], sum_csv_rows: list[dict], out_dir: str):
    if not exp3_rows:
        return
    out_md.append("## Experiment 3: Multi-Query Amortization (50–100 Queries / Map)\n")
    out_md.append("Includes offline landmark bank construction time ($T_{\\text{off}}$) once per map plus per-query online time ($t_{\\text{init}} + t_{\\text{search}}$), vs. per-query `APEX` (build + search without cache reuse) and `SVH`.\n")

    eval_off = {}
    for lr in lazy_eval_rows:
        if lr.get("exp") == "exp3":
            eval_off[(lr["map_id"], int(lr["M"]))] = float(lr["offline_ms"])

    by_map = defaultdict(list)
    for r in exp3_rows:
        if is_ok(r):
            by_map[(r["map_id"], int(r["M"]))].append(r)

    out_md.append("| Map | $M$ | Queries ($Q$) | Solver | Offline Bank (ms) | `dh_lazy` Online/Q (ms) | `APEX` Total/Q (ms) | `SVH` Total/Q (ms) | Total@Q (`SVH` / `APEX` / `DH-Lazy`, s) | Break-Even $Q^*$ vs `APEX` | Break-Even $Q^*$ vs `SVH` |")
    out_md.append("| :--- | :---: | :---: | :--- | ---: | ---: | ---: | ---: | :---: | :---: | :---: |")

    curves = []
    for (mid, M), mrows in sorted(by_map.items()):
        # Choose primary solver: L_BOA_MVH at M=2 (and show BOBA_MVH_2C if present), FAST3 at M=3
        sol_cands = ["L_BOA_MVH", "BOBA_MVH_2C"] if M == 2 else ["FAST3"]
        for sol in sol_cands:
            s_rows = [r for r in mrows if r["solver"] == sol]
            if not s_rows:
                continue
            q_apex = defaultdict(list)
            q_dhl = defaultdict(list)
            for r in s_rows:
                if r["heuristic_family"] == "apex":
                    q_apex[r["query_id"]].append(r)
                elif r["heuristic_family"] == "dh_lazy":
                    q_dhl[r["query_id"]].append(r)
            comm = sorted(set(q_apex.keys()) & set(q_dhl.keys()))
            if not comm:
                continue
            for qid in comm:
                q_apex[qid].sort(key=eff_k)
                q_dhl[qid].sort(key=eff_k)

            # Best shared K for apex and dh_lazy
            def best_per_q(qdict, exclude_k1=True):
                best_t = 1e30
                best_rg = None
                for rg in [1, 16, 32, 64, 10**9]:
                    if exclude_k1 and rg == 1:
                        continue
                    vals = []
                    for qid in comm:
                        lst = qdict[qid]
                        m = [x for x in lst if eff_k(x) == rg]
                        if m:
                            vals.append(m[0])
                        elif eff_k(lst[-1]) >= 10**9 or int(lst[-1]["max_k_actual"]) <= rg:
                            vals.append(lst[-1])
                    if len(vals) == len(comm):
                        # Note: for apex, build_time_ms is per-query; for dh_lazy, online cost is init_time_ms + search_time_ms
                        t_avg = statistics.mean(
                            (float(x["build_time_ms"]) if x["heuristic_family"] == "apex" else float(x["init_time_ms"])) + float(x["search_time_ms"])
                            for x in vals
                        )
                        if t_avg < best_t:
                            best_t = t_avg
                            best_rg = rg
                return best_t, best_rg

            apex_q, apex_k = best_per_q(q_apex, exclude_k1=True)
            dhl_q, dhl_k = best_per_q(q_dhl, exclude_k1=True)

            # SVH baseline
            svh_name = "BOA_FAST" if (M == 2 and sol == "L_BOA_MVH") else ("BOBA_2C" if M == 2 else sol)
            svh_vals = []
            if M == 2:
                sv_map = {r["query_id"]: r for r in mrows if r["heuristic_family"] == "svh" and r["solver"] == svh_name}
                if len(sv_map) >= len(comm):
                    svh_vals = [float(sv_map[qid]["init_time_ms"]) + float(sv_map[qid]["search_time_ms"]) for qid in comm if qid in sv_map]
            if not svh_vals:
                for qid in comm:
                    k1 = [x for x in q_dhl[qid] if int(x["k_cap"]) == 1]
                    if k1:
                        svh_vals.append(float(k1[0]["init_time_ms"]) + float(k1[0]["search_time_ms"]))
            svh_q = statistics.mean(svh_vals) if svh_vals else apex_q

            off_ms = eval_off.get((mid, M), float(q_dhl[comm[0]][0]["build_time_ms"]) * len(comm))
            Q = len(comm)
            tot_svh_s = (Q * svh_q) / 1000.0
            tot_apx_s = (Q * apex_q) / 1000.0
            tot_dhl_s = (off_ms + Q * dhl_q) / 1000.0

            q_star_apx = str(math.ceil(off_ms / (apex_q - dhl_q))) if apex_q > dhl_q + 1e-6 else "No ($t_{\\text{DH}} \\ge t_{\\text{APEX}}$)"
            q_star_svh = str(math.ceil(off_ms / (svh_q - dhl_q))) if svh_q > dhl_q + 1e-6 else "No ($t_{\\text{DH}} \\ge t_{\\text{SVH}}$)"

            out_md.append(
                f"| `{mid}` | {M} | {Q} | `{sol}` | {off_ms:,.1f} | {dhl_q:.2f} | {apex_q:.2f} | {svh_q:.2f} | "
                f"{tot_svh_s:.2f}s / {tot_apx_s:.2f}s / **{tot_dhl_s:.2f}s** | **{q_star_apx}** | **{q_star_svh}** |"
            )
            sum_csv_rows.append({
                "experiment": "Exp3", "map_id": mid, "M": M, "solver": sol, "Q": Q,
                "offline_ms": f"{off_ms:.1f}", "dh_lazy_q_ms": f"{dhl_q:.3f}",
                "apex_q_ms": f"{apex_q:.3f}", "svh_q_ms": f"{svh_q:.3f}",
                "tot_svh_s": f"{tot_svh_s:.3f}", "tot_apex_s": f"{tot_apx_s:.3f}",
                "tot_dhl_s": f"{tot_dhl_s:.3f}", "q_star_apex": q_star_apx, "q_star_svh": q_star_svh
            })
            if sol in ("L_BOA_MVH", "FAST3"):
                curves.append((mid, M, Q, off_ms, dhl_q, apex_q, svh_q))
        out_md.append("")

    if HAS_MPL and curves:
        n_c = len(curves)
        ncols = min(3, n_c)
        nrows = (n_c + ncols - 1) // ncols
        fig, axes = plt.subplots(nrows, ncols, figsize=(4.5 * ncols, 3.6 * nrows), squeeze=False)
        for idx, (mid, M, Q, off_ms, dhl_q, apx_q, svh_q) in enumerate(curves):
            ax = axes[idx // ncols][idx % ncols]
            qs = list(range(1, Q + 1))
            ax.plot(qs, [q * svh_q / 1000.0 for q in qs], "--", color="#7f7f7f", label="SVH")
            ax.plot(qs, [q * apx_q / 1000.0 for q in qs], "-", color="#ff7f0e", label="APEX (per-query)")
            ax.plot(qs, [(off_ms + q * dhl_q) / 1000.0 for q in qs], "-", color="#2ca02c", linewidth=2, label="DH Lazy V4 (with offline)")
            ax.set_title(f"{mid} (M={M})", fontsize=9)
            ax.set_xlabel("Queries (Q)")
            ax.set_ylabel("Cumulative Time (s)")
            ax.grid(True, alpha=0.3)
            ax.legend(fontsize=7)
        for idx in range(n_c, nrows * ncols):
            axes[idx // ncols][idx % ncols].axis("off")
        fig.tight_layout()
        fig.savefig(os.path.join(out_dir, "dh_amortization_curves.png"), dpi=160)
        plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()

    e1 = load_csv(os.path.join(args.out_dir, "exp1_ablation.csv"))
    e2 = load_csv(os.path.join(args.out_dir, "exp2_eager_vs_lazy.csv"))
    e3 = load_csv(os.path.join(args.out_dir, "exp3_amortization.csv"))
    lz = load_csv(os.path.join(args.out_dir, "dh_lazy_eval.csv"))

    all_rows = e1 + e2 + e3
    n_tot = len(all_rows)
    n_ok = sum(1 for r in all_rows if r.get("bit_status") == "BIT-OK")
    n_to = sum(1 for r in all_rows if r.get("bit_status") == "TIMEOUT")
    n_mm = sum(1 for r in all_rows if r.get("bit_status") == "MISMATCH")

    out_md = [
        "# FAST-MO-DH V4 Deep-Dive Evaluation Report\n",
        f"- **Audit:** `total_rows={n_tot}` | `BIT-OK={n_ok}` | `TIMEOUT={n_to}` | **`MISMATCH={n_mm}`** | `EAGER_MVH=0`\n",
    ]
    sum_csv_rows = []
    summarize_exp1(e1, out_md, sum_csv_rows, args.out_dir)
    summarize_exp2(e2, lz, out_md, sum_csv_rows, args.out_dir)
    summarize_exp3(e3, lz, out_md, sum_csv_rows, args.out_dir)

    md_path = os.path.join(args.out_dir, "dh_deep_dive_report.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out_md) + "\n")

    if sum_csv_rows:
        cols = []
        for r in sum_csv_rows:
            for k in r.keys():
                if k not in cols:
                    cols.append(k)
        csv_path = os.path.join(args.out_dir, "dh_deep_dive_summary.csv")
        with open(csv_path, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in sum_csv_rows:
                w.writerow(r)

    print(f"[DH SUMMARY] rows={n_tot} BIT-OK={n_ok} TIMEOUT={n_to} MISMATCH={n_mm} report={md_path}")
    return 0 if n_mm == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())

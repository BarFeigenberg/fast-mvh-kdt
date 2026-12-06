#!/usr/bin/env python3
"""
Create a single-page executive summary PDF table from summary_tables_ariel.csv.
"""
import argparse
import csv
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages


def fmt_int(val: str) -> str:
    return f"{int(round(float(val))):,}"


def fmt_float1(val: str) -> str:
    return f"{float(val):,.1f}"


def fmt_float2(val: str) -> str:
    return f"{float(val):.2f}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv", required=True)
    ap.add_argument("--out-pdf", required=True)
    args = ap.parse_args()

    with open(args.csv, "r", encoding="utf-8") as f:
        all_rows = list(csv.DictReader(f))

    # Build a crisp 1-page summary (~36 rows):
    # - M=2: BOA_FAST 1 (SVH), BOBA_MVH_2C (1, 16, max), L_BOA_MVH (16, max) for APEX & DH
    # - M=3..6: FAST3 (1, 16, max) + FAST3_HKDT (max) for APEX & DH
    selected = []
    for M in ["2", "3", "4", "5", "6"]:
        for heur in ["apex", "dh"]:
            sub = [r for r in all_rows if r["M"] == M and r["heuristic_family"] == heur]
            if M == "2":
                picks = [
                    ("BOA_FAST", "1 (SVH)"),
                    ("BOBA_MVH_2C", "1"),
                    ("BOBA_MVH_2C", "16"),
                    ("BOBA_MVH_2C", "max"),
                    ("L_BOA_MVH", "max"),
                ]
            else:
                picks = [
                    ("FAST3", "1"),
                    ("FAST3", "16"),
                    ("FAST3", "max"),
                    ("FAST3_HKDT", "max"),
                ]
            for base, k_match in picks:
                for r in sub:
                    k_val = r["max heuristics num"]
                    if r["baseline algorithm"] == base and (
                        k_val == k_match or (k_match == "max" and k_val.startswith("max "))
                    ):
                        selected.append(r)
                        break

    headers = [
        "M",
        "heur",
        "max\nheuristics num",
        "avg num",
        "expanded\nnodes",
        "times",
        "constant time\nper node",
        "pareto\nsize",
        "how many\ndominance checks",
        "baseline\nalgorithm",
    ]

    table_rows = []
    for r in selected:
        table_rows.append([
            r["M"],
            r["heuristic_family"].upper(),
            r["max heuristics num"],
            fmt_float2(r["avg num"]),
            fmt_float1(r["expanded nodes"]),
            f"{float(r['times']):.2f} ms",
            f"{float(r['constant time per node']):.2f} us",
            fmt_float1(r["pareto size"]),
            fmt_int(r["how many dominance checks"]),
            r["baseline algorithm"],
        ])

    fig, ax = plt.subplots(figsize=(11.69, 8.27))  # 1-page Landscape A4
    ax.axis("off")
    ax.set_title(
        "MVH Cardinality Scaling — Executive 1-Page Summary (All Playgrounds, M = 2..6, APEX & DH)",
        fontsize=12.0,
        fontweight="bold",
        pad=8,
        loc="left",
        color="#1b2a4a",
    )

    col_widths = [0.035, 0.055, 0.11, 0.07, 0.105, 0.09, 0.11, 0.07, 0.175, 0.14]
    tbl = ax.table(
        cellText=table_rows,
        colLabels=headers,
        colWidths=col_widths,
        loc="upper center",
        cellLoc="center",
    )
    tbl.auto_set_font_size(False)
    font_sz = 7.1
    tbl.set_fontsize(font_sz)
    tbl.scale(1.0, 1.02)

    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d0d7de")
        cell.set_linewidth(0.45)
        if r == 0:
            cell.set_facecolor("#1b2a4a")
            cell.set_height(cell.get_height() * 1.65)
            cell.set_text_props(color="white", fontweight="bold", fontsize=font_sz, va="center")
        else:
            row_vals = table_rows[r - 1]
            m_val = int(row_vals[0])
            is_svh = "SVH" in row_vals[2] or row_vals[2] == "1"
            if is_svh:
                cell.set_facecolor("#e8f1fa")
            elif m_val % 2 == 0:
                cell.set_facecolor("#f8fafc")
            else:
                cell.set_facecolor("#ffffff")
            if c == 9:
                cell.set_text_props(family="monospace")

    fig.text(
        0.015,
        0.012,
        "Milestones shown per (M, heuristic): 1 (SVH baseline), 16 (knee), max (saturated MVH), plus HKDT/L_BOA comparison at max.",
        fontsize=7.2,
        color="#4a5568",
    )
    fig.tight_layout(rect=[0.01, 0.025, 0.99, 0.97])

    os.makedirs(os.path.dirname(args.out_pdf), exist_ok=True)
    with PdfPages(args.out_pdf) as pdf:
        pdf.savefig(fig)
    plt.close(fig)
    print(f"[1-PAGE PDF OK] rows={len(table_rows)} -> {args.out_pdf}")


if __name__ == "__main__":
    main()

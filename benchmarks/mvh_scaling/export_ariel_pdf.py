#!/usr/bin/env python3
"""
Render Prof. Ariel Felner's 8-column summary_tables_ariel.md to a clean landscape PDF.
Uses matplotlib.backends.backend_pdf.PdfPages (vector text, zero external binaries).
"""
import argparse
import os
import re

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages


def parse_md_sections(md_path: str):
    sections = []
    cur_title = None
    cur_headers = None
    cur_rows = []

    with open(md_path, "r", encoding="utf-8") as f:
        for raw in f:
            ln = raw.strip()
            if ln.startswith("### "):
                if cur_title and cur_rows:
                    sections.append((cur_title, cur_headers, cur_rows))
                cur_title = ln[4:].replace("`", "").replace("$", "")
                cur_headers = None
                cur_rows = []
            elif ln.startswith("|"):
                cells = [c.strip().replace("`", "").replace("**", "") for c in ln.strip("|").split("|")]
                if all(re.fullmatch(r":?-+:?", c) for c in cells):
                    continue
                if cur_headers is None:
                    cur_headers = cells
                else:
                    cur_rows.append(cells)

    if cur_title and cur_rows:
        sections.append((cur_title, cur_headers, cur_rows))
    return sections


def render_table_page(pdf: PdfPages, title: str, headers: list[str], rows: list[list[str]], page_note: str = ""):
    n_rows = len(rows)
    fig, ax = plt.subplots(figsize=(11.69, 8.27))  # Landscape A4
    ax.axis("off")

    full_title = f"Multi-Playground MVH Cardinality Scaling — {title}"
    if page_note:
        full_title += f" ({page_note})"
    ax.set_title(full_title, fontsize=12.5, fontweight="bold", pad=12, loc="left", color="#1b2a4a")

    col_widths = [0.11, 0.08, 0.12, 0.10, 0.13, 0.09, 0.19, 0.16]
    wrapped_headers = [
        h.replace("max heuristics num", "max\nheuristics num")
         .replace("constant time per node", "constant time\nper node")
         .replace("how many dominance checks", "how many\ndominance checks")
         .replace("expanded nodes", "expanded\nnodes")
         .replace("baseline algorithm", "baseline\nalgorithm")
        for h in headers
    ]
    tbl = ax.table(
        cellText=rows,
        colLabels=wrapped_headers,
        colWidths=col_widths,
        loc="upper center",
        cellLoc="center",
    )
    tbl.auto_set_font_size(False)
    font_sz = 8.5 if n_rows <= 22 else 7.6
    tbl.set_fontsize(font_sz)
    row_scale = min(1.55, max(1.05, 19.0 / max(1, n_rows + 1)))
    tbl.scale(1.0, row_scale)

    for (r, c), cell in tbl.get_celld().items():
        cell.set_edgecolor("#d0d7de")
        cell.set_linewidth(0.5)
        if r == 0:
            cell.set_facecolor("#1b2a4a")
            cell.set_height(cell.get_height() * 1.75)
            cell.set_text_props(color="white", fontweight="bold", fontsize=font_sz, va="center")
        else:
            row_vals = rows[r - 1]
            is_svh = "SVH" in row_vals[0] or row_vals[0] == "1"
            if is_svh:
                cell.set_facecolor("#eaf2f8")
            elif r % 2 == 0:
                cell.set_facecolor("#f6f8fa")
            else:
                cell.set_facecolor("#ffffff")
            if c == 7:
                cell.set_text_props(family="monospace")

    fig.tight_layout(rect=[0.01, 0.02, 0.99, 0.96])
    pdf.savefig(fig)
    plt.close(fig)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", required=True)
    ap.add_argument("--out-pdf", required=True)
    args = ap.parse_args()

    sections = parse_md_sections(args.md)
    if not sections:
        raise RuntimeError(f"No markdown tables parsed from {args.md}")

    os.makedirs(os.path.dirname(os.path.abspath(args.out_pdf)), exist_ok=True)
    max_rows_per_page = 27
    pages = 0
    with PdfPages(args.out_pdf) as pdf:
        for title, headers, rows in sections:
            if len(rows) <= max_rows_per_page:
                render_table_page(pdf, title, headers, rows)
                pages += 1
            else:
                for i in range(0, len(rows), max_rows_per_page):
                    chunk = rows[i:i + max_rows_per_page]
                    part = f"part {i // max_rows_per_page + 1}/{(len(rows) + max_rows_per_page - 1) // max_rows_per_page}"
                    render_table_page(pdf, title, headers, chunk, part)
                    pages += 1

    print(f"[PDF OK] Wrote {pages} pages ({len(sections)} tables) to {args.out_pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

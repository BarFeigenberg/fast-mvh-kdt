# Fast MVH Mechanism & K-d Tree Comparison Report

- **Audit:** `total_rows=12` | `MISMATCH=0` | Bit-identical Pareto fronts verified via canonical sorted SHA-256.

## 1. Paired Architecture Comparison by Dimension ($M = 3..6$, $K = \max$)

| M (Paired) | Avg |P*| | Avg Exp | Architecture | K-d Trees Active | Time (ms) | us/node | Dominance Checks | Dom Check Reduct | Speedup vs Maya | Pure KDT Speedup |
| :---: | ---: | ---: | :--- | :--- | ---: | ---: | ---: | ---: | :---: | :---: |
| 4 (1) | 9,920.0 | 81,207.0 | Maya Baseline (Original) | `0 (Linear)` | 1,974.25 | 24.31 | call-only | - | **1.00x** | - |
| 4 (1) | 9,920.0 | 81,207.0 | Linear Baseline (Flat OPEN) | `0 (Linear)` | 1,201.53 | 14.80 | 494,711,241 | **0.0%** | **1.64x** | **1.00x** |
| 4 (1) | 9,920.0 | 81,207.0 | + Goal Frontier KDT (T) | `1 (Goal T)` | 1,084.28 | 13.35 | 339,691,774 | **31.3%** | **1.82x** | **1.11x** |
| 4 (1) | 9,920.0 | 81,207.0 | + Goal & Local KDTs (T, F) | `2 (T, F)` | 1,030.88 | 12.69 | 320,545,706 | **35.2%** | **1.92x** | **1.17x** |
| 4 (1) | 9,920.0 | 81,207.0 | FAST-MVH Full (3 KDTs + Witness) | `3 (T, F, R) + Cache` | 615.30 | 7.58 | 132,553,973 | **73.2%** | **3.21x** | **1.95x** |
| 4 (1) | 9,920.0 | 81,207.0 | FAST-MVH + Heuristic KDT (4 KDTs) | `4 (T, F, R, H)` | 794.59 | 9.78 | 54,220,727 | **89.0%** | **2.48x** | **1.51x** |

## 2. High-Pareto / Stress Spotlights

| M | Domain | Map / Query | Heur (maxK) | |P*| | Maya Orig (ms) | Linear Flat (ms) | FAST-MVH (ms) | HKDT (ms) | Dom Checks (Linear -> FAST -> HKDT) | Speedup vs Maya | Pure KDT Speedup |
| :---: | :--- | :--- | :--- | ---: | ---: | ---: | ---: | ---: | :--- | :---: | :---: |
| 4 | Grids | `grid_16x16_M4_rho-0.6` `diag_full` | `apex` (K=0) | 9,920 | 1,938.1 | 833.1 | **409.2** | 455.6 | 306,045,548 -> 35,390,259 -> 38,789,013 | **4.74x** | **2.04x** |
| 4 | Grids | `grid_16x16_M4_rho-0.6` `diag_full` | `apex` (K=0) | 9,920 | 1,974.2 | 1,201.5 | **615.3** | 794.6 | 494,711,241 -> 132,553,973 -> 54,220,727 | **3.21x** | **1.95x** |

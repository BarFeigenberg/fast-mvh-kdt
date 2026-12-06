# FAST-MO-DH V4 Deep-Dive Evaluation Report

- **Audit:** `total_rows=140` | `BIT-OK=140` | `TIMEOUT=0` | **`MISMATCH=0`** | `EAGER_MVH=0`

## Experiment 1: Legacy DH (V3) vs. Multi-Objective DH (V4) Ablation

Compares **`V3_legacy`** (`fps_sum`, $L=6$, top-$3$, $\varepsilon_L=0.05$, reps=$D+1$) against **`V4_L16`** (`mo_fps`, $L=16$, top-$6$, tight $\varepsilon_L$, knee reps=$\max(8,2D+2)$) and **`V4_L32`** ($L=32$, top-$8$, `dh_lazy`). All comparisons use strictly paired common-solved query sets.

### 1A. Paired V3 vs. V4 (`L=16`) Head-to-Head Across All Tested Maps

| Domain | $M$ | Solver | Config / Family | Avg $|H(s)|$ | Max $K$ | $K=1$ Exp | Best MVH Exp (Reduct) | Optimal $K^*$ | Search Time ($K=1 \to K^*$, Speedup) | Paired |
| :--- | :---: | :--- | :--- | :---: | :---: | ---: | :---: | :---: | :---: | :---: |
| MovingAI | 2 | `BOBA_MVH_1C` | `V3_legacy` `dh` | 2.54 | 5 | 112.0 | 83.0 (**25.9%**) | **1** | 0.06 $\to$ 0.06 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_1C` | `V4_L16` `dh` | 5.24 | 18 | 112.0 | 46.0 (**58.9%**) | **16** | 0.05 $\to$ 0.03 ms (**1.73x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_1C` | `V4_L16` `dh_lazy` | 5.49 | 26 | 112.0 | 46.0 (**58.9%**) | **1** | 0.08 $\to$ 0.08 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_1C` | `V4_L32` `dh_lazy` | 6.11 | 29 | 112.0 | 46.0 (**58.9%**) | **1** | 0.05 $\to$ 0.05 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_1C` | `V3_legacy` `apex` | 3.91 | 9 | 112.0 | 40.0 (**64.3%**) | **1** | 0.06 $\to$ 0.06 ms (**1.00x**) | 1 |

| MovingAI | 2 | `BOBA_MVH_2C` | `V3_legacy` `dh` | 1.63 | 5 | 79.0 | 79.0 (**0.0%**) | **8** | 0.65 $\to$ 0.39 ms (**1.68x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V4_L16` `dh` | 5.24 | 18 | 79.0 | 46.0 (**41.8%**) | **1** | 0.33 $\to$ 0.33 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V4_L16` `dh_lazy` | 8.88 | 37 | 79.0 | 44.0 (**44.3%**) | **1** | 0.44 $\to$ 0.44 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V4_L32` `dh_lazy` | 9.41 | 38 | 79.0 | 46.0 (**41.8%**) | **1** | 0.44 $\to$ 0.44 ms (**1.00x**) | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V3_legacy` `apex` | 3.91 | 9 | 79.0 | 40.0 (**49.4%**) | **16** | 0.99 $\to$ 0.52 ms (**1.90x**) | 1 |

| MovingAI | 2 | `L_BOA_MVH` | `V3_legacy` `dh` | 1.51 | 5 | 95.0 | 95.0 (**0.0%**) | **4** | 0.04 $\to$ 0.03 ms (**1.23x**) | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V4_L16` `dh` | 4.49 | 18 | 95.0 | 91.0 (**4.2%**) | **1** | 0.02 $\to$ 0.02 ms (**1.00x**) | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V4_L16` `dh_lazy` | 4.37 | 18 | 95.0 | 91.0 (**4.2%**) | **1** | 0.05 $\to$ 0.05 ms (**1.00x**) | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V4_L32` `dh_lazy` | 4.88 | 23 | 95.0 | 91.0 (**4.2%**) | **1** | 0.05 $\to$ 0.05 ms (**1.00x**) | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V3_legacy` `apex` | 3.38 | 9 | 95.0 | 84.0 (**11.6%**) | **1** | 0.04 $\to$ 0.04 ms (**1.00x**) | 1 |

### 1B. `V4_L16` ($L=16$) vs. `V4_L32` ($L=32$) Scaling (`dh_lazy` Paired Subset)

| Domain | $M$ | Solver | Config | Avg $|H(s)|$ | Max $K$ | Max Exp. Reduct | Peak Speedup vs $K=1$ | Paired |
| :--- | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| MovingAI | 2 | `BOBA_MVH_1C` | `V4_L16` | 5.49 | 26 | 58.9% | **1.00x** | 1 |
| MovingAI | 2 | `BOBA_MVH_1C` | `V4_L32` | 6.11 | 29 | 58.9% | **1.00x** | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V4_L16` | 8.88 | 37 | 44.3% | **1.00x** | 1 |
| MovingAI | 2 | `BOBA_MVH_2C` | `V4_L32` | 9.41 | 38 | 41.8% | **1.00x** | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V4_L16` | 4.37 | 18 | 4.2% | **1.00x** | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `V4_L32` | 4.88 | 23 | 4.2% | **1.00x** | 1 |

## Experiment 2: Eager `dh` vs. Lazy On-Demand `dh_lazy` vs. `APEX` vs. `SVH`

Measures per-query **online total time** (`Init/Materialization + Search`) and **% of graph states $|V|$ actually evaluated** on demand.

| Domain | $M$ | Solver | Method | $K^*$ | Avg $|H|$ | Online Prep (ms) | Search Time (ms) | **Online Total (ms)** | States Eval (% of $|V|$) | Offline Bank (ms) | Paired |
| :--- | :---: | :--- | :--- | :---: | :---: | ---: | ---: | ---: | :---: | ---: | :---: |
| MovingAI | 2 | `L_BOA_MVH` | `SVH (K=1)` | 1 | 1.00 | 0.19 | 0.03 | **0.21** | N/A | 0.0 | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `apex` | **16** | 3.38 | 0.63 | 0.02 | **0.66** | corridor | 0.0 | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `dh` | **32** | 4.49 | 16.18 | 0.02 | **16.20** | ~100% corridor | 547.6 | 1 |
| MovingAI | 2 | `L_BOA_MVH` | `dh_lazy` | **4** | 2.65 | 0.19 | 14.98 | **15.17** | 5.5% | 547.6 | 1 |

| US_Roads | 4 | `FAST3` | `SVH (K=1)` | 1 | 1.00 | 0.16 | 0.16 | **0.31** | N/A | 0.0 | 1 |
| US_Roads | 4 | `FAST3` | `apex` | **4** | 1.00 | 0.52 | 0.14 | **0.66** | corridor | 0.0 | 1 |
| US_Roads | 4 | `FAST3` | `dh` | **4** | 1.02 | 0.66 | 0.09 | **0.75** | ~100% corridor | 58.2 | 1 |
| US_Roads | 4 | `FAST3` | `dh_lazy` | **8** | 2.36 | 0.16 | 0.98 | **1.14** | 5.3% | 58.2 | 1 |

| US_Roads | 4 | `FAST3_HKDT` | `SVH (K=1)` | 1 | 1.00 | 0.16 | 0.17 | **0.33** | N/A | 0.0 | 1 |
| US_Roads | 4 | `FAST3_HKDT` | `apex` | **4** | 1.00 | 0.52 | 0.11 | **0.63** | corridor | 0.0 | 1 |
| US_Roads | 4 | `FAST3_HKDT` | `dh` | **4** | 1.02 | 0.66 | 0.09 | **0.75** | ~100% corridor | 58.2 | 1 |
| US_Roads | 4 | `FAST3_HKDT` | `dh_lazy` | **4** | 1.82 | 0.16 | 1.08 | **1.23** | 5.3% | 58.2 | 1 |

## Experiment 3: Multi-Query Amortization (50–100 Queries / Map)

Includes offline landmark bank construction time ($T_{\text{off}}$) once per map plus per-query online time ($t_{\text{init}} + t_{\text{search}}$), vs. per-query `APEX` (build + search without cache reuse) and `SVH`.

| Map | $M$ | Queries ($Q$) | Solver | Offline Bank (ms) | `dh_lazy` Online/Q (ms) | `APEX` Total/Q (ms) | `SVH` Total/Q (ms) | Total@Q (`SVH` / `APEX` / `DH-Lazy`, s) | Break-Even $Q^*$ vs `APEX` | Break-Even $Q^*$ vs `SVH` |
| :--- | :---: | :---: | :--- | ---: | ---: | ---: | ---: | :---: | :---: | :---: |
| `US_ChicagoSketch` | 2 | 5 | `L_BOA_MVH` | 115.3 | 1.24 | 0.70 | 0.22 | 0.00s / 0.00s / **0.12s** | **No ($t_{\text{DH}} \ge t_{\text{APEX}}$)** | **No ($t_{\text{DH}} \ge t_{\text{SVH}}$)** |


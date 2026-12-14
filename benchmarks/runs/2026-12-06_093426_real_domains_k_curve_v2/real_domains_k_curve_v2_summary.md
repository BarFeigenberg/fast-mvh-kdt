# Expanded Real Engineered Domains: K-Curve & Head-to-Head Study (v2)
- LOO rows: `1660` | Fixed-cohort full-sweep queries: `60/67` | Within-K SHA-256 Mismatches: `0`

## 1. Head-to-Head vs. Maya Baseline (`ORACLE_BASELINE`, All Queries & K)
| Solver | Win Rate vs Maya | Median Speedup vs Maya | Max Speedup vs Maya | Timeouts |
| :--- | :---: | :---: | :---: | :---: |
| Maya Baseline (0 KDT) | — | 1.00x | 1.00x | **41** |
| + Goal KDT (1 KDT) | 309/332 (**93.1%**) | **3.79x** | **44.72x** | **23** |
| + Local KDT (2 KDT) | 315/332 (**94.9%**) | **3.87x** | **39.42x** | **17** |
| FAST-MVH Full (3 KDT) | 315/332 (**94.9%**) | **4.07x** | **28.88x** | **17** |
| FAST-MVH + HKDT (4 KDT) | 313/332 (**94.3%**) | **3.75x** | **33.33x** | **18** |

## 2. MVH (`K>1`) vs. SVH (`K=1`) Self-Comparison (No-Timeout Queries Only)
| Solver | Instances (No T/O) | MVH Beats SVH | Win Rate | Median Best Speedup vs K=1 | Median Expansion Drop at Max K |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Maya Baseline (0 KDT) | 60 | 44/60 | **73.3%** | 1.19x | **-17.9%** |
| + Goal KDT (1 KDT) | 62 | 50/62 | **80.6%** | 1.16x | **-18.3%** |
| + Local KDT (2 KDT) | 64 | 52/64 | **81.2%** | 1.29x | **-19.8%** |
| FAST-MVH Full (3 KDT) | 64 | 51/64 | **79.7%** | 1.18x | **-19.8%** |
| FAST-MVH + HKDT (4 KDT) | 63 | 43/63 | **68.3%** | 1.09x | **-18.4%** |

## 3. Rebuilt `FAST3_WIT` vs. `FAST3` (`mvh_study_runner.exe`)
- Rows: `656` | Mismatches: `0`
- Median speedup (all `K`): **1.05x** (316 pairs)
- Median speedup (`K >= 32` or `max`): **1.06x** (max **2.37x**, median `cmp_chooseh` reduction **1.94x**)

# Real Engineered Domains: K vs. Runtime & MVH-vs-SVH Win Rate
- Total rows: `510` | SHA-256 Mismatches: `105`

## MVH-vs-SVH Win Rate by Base Algorithm (Real Non-Grid Domains)
| Algorithm | Instances Tested | MVH Beats SVH (K>1 < K=1) | Win Rate | Median Best Speedup vs K=1 | Timeouts |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Maya Baseline (0 KDT) | 26 | 13/26 | **50.0%** | 1.04x | 0 |
| + Goal KDT (1 KDT) | 26 | 13/26 | **50.0%** | 1.01x | 0 |
| + Local KDT (2 KDT) | 26 | 17/26 | **65.4%** | 1.05x | 0 |
| FAST-MVH Full (3 KDT) | 26 | 17/26 | **65.4%** | 1.09x | 0 |
| FAST-MVH + HKDT (4 KDT) | 26 | 20/26 | **76.9%** | 1.10x | 0 |

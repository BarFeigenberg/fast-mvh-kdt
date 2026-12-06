# Real Engineered Domains: K vs. Runtime & MVH-vs-SVH Win Rate
- Total rows: `645` | SHA-256 Mismatches: `75`

## MVH-vs-SVH Win Rate by Base Algorithm (Real Non-Grid Domains)
| Algorithm | Instances Tested | MVH Beats SVH (K>1 < K=1) | Win Rate | Median Best Speedup vs K=1 | Timeouts |
| :--- | :---: | :---: | :---: | :---: | :---: |
| Maya Baseline (0 KDT) | 28 | 23/28 | **82.1%** | 1.18x | 7 |
| + Goal KDT (1 KDT) | 28 | 21/28 | **75.0%** | 1.16x | 0 |
| + Local KDT (2 KDT) | 28 | 23/28 | **82.1%** | 1.13x | 0 |
| FAST-MVH Full (3 KDT) | 28 | 23/28 | **82.1%** | 1.18x | 0 |
| FAST-MVH + HKDT (4 KDT) | 28 | 18/28 | **64.3%** | 1.15x | 0 |

# Multi-Domain Complex Instance Sweep: `IDEAL_DEF_H0` vs `FAST3`

- Generated: `2026-12-03T18:54:43.032808`
- Total rows: `78`

## [US_Roads] US_NY_sub1500_M4_apex_K0 (M=4, maxK=211)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 5.9 | 1.00x | 503 | 245 | 357471 | 439045 | 154 | OK |
| `FAST_LEX_HKDT_WIT` | 4.1 | 1.44x | 503 | 245 | 105123 | 186697 | 154 | OK |
| `FAST_LEX_LAZY_HKDT` | 3.8 | 1.55x | 503 | 245 | 75029 | 156603 | 154 | OK |
| `IDEAL_DEF_H0_LIN` | 2.2 | 2.68x | 503 | 202 | 80574 | 234130 | 154 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 4.5 | 1.31x | 503 | 202 | 71528 | 225084 | 154 | OK |
| `OPEN_NORMSUM_DEF` | 10.6 | 0.56x | 2247 | 124 | 16569 | 638922 | 202 | MISMATCH |

## [US_Roads] US_NY_sub1500_M4_dh_K256 (M=4, maxK=9)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 13.1 | 1.00x | 3341 | 14 | 289722 | 963795 | 495 | OK |
| `FAST_LEX_HKDT_WIT` | 19.8 | 0.66x | 3341 | 14 | 246454 | 926508 | 495 | OK |
| `FAST_LEX_LAZY_HKDT` | 19.2 | 0.68x | 3341 | 14 | 246454 | 926508 | 495 | OK |
| `IDEAL_DEF_H0_LIN` | 12.4 | 1.06x | 3341 | 163 | 318 | 966324 | 495 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 12.5 | 1.05x | 3341 | 163 | 318 | 966324 | 495 | OK |
| `OPEN_NORMSUM_DEF` | 32.8 | 0.40x | 7141 | 21 | 440 | 1789654 | 423 | MISMATCH |

## [US_Roads] US_NY_sub1500_M5_dh_K256 (M=5, maxK=61)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 189.4 | 1.00x | 27064 | 176 | 2170456 | 8817786 | 5012 | OK |
| `FAST_LEX_HKDT_WIT` | 198.7 | 0.95x | 27064 | 176 | 1017274 | 7571646 | 5012 | OK |
| `FAST_LEX_LAZY_HKDT` | 208.2 | 0.91x | 27064 | 176 | 1017387 | 7571759 | 5012 | OK |
| `IDEAL_DEF_H0_LIN` | 164.4 | 1.15x | 27064 | 2837 | 92725 | 8871742 | 5012 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 175.5 | 1.08x | 27064 | 2837 | 92725 | 8871742 | 5012 | OK |
| `OPEN_NORMSUM_DEF` | 363.3 | 0.52x | 38763 | 671 | 33667 | 13099805 | 4003 | MISMATCH |

## [US_Roads] US_BAY_sub1500_M4_apex_K0 (M=4, maxK=24)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 1.5 | 1.00x | 158 | 228 | 7295 | 12864 | 16 | OK |
| `FAST_LEX_HKDT_WIT` | 1.3 | 1.15x | 158 | 228 | 5713 | 11282 | 16 | OK |
| `FAST_LEX_LAZY_HKDT` | 1.4 | 1.07x | 158 | 228 | 5713 | 11282 | 16 | OK |
| `IDEAL_DEF_H0_LIN` | 1.3 | 1.15x | 158 | 169 | 2478 | 12302 | 16 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 1.1 | 1.36x | 158 | 169 | 2478 | 12302 | 16 | OK |
| `OPEN_NORMSUM_DEF` | 2.3 | 0.65x | 316 | 90 | 5100 | 33235 | 32 | MISMATCH |

## [US_Roads] US_BAY_sub1500_M4_dh_K256 (M=4, maxK=8)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 32.9 | 1.00x | 10251 | 1346 | 1286280 | 4606050 | 133 | OK |
| `FAST_LEX_HKDT_WIT` | 25.9 | 1.27x | 10251 | 1346 | 499936 | 3513192 | 133 | OK |
| `FAST_LEX_LAZY_HKDT` | 28.2 | 1.17x | 10251 | 1346 | 499936 | 3513192 | 133 | OK |
| `IDEAL_DEF_H0_LIN` | 27.4 | 1.20x | 10251 | 3351 | 215506 | 4733755 | 133 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 29.4 | 1.12x | 10251 | 3351 | 215506 | 4733755 | 133 | OK |
| `OPEN_NORMSUM_DEF` | 21.8 | 1.51x | 9376 | 300 | 22902 | 3421684 | 91 | MISMATCH |

## [MovingAI] MAI_dao_arena_M4_apex_K0 (M=4, maxK=94)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 63412.8 | 1.00x | 213534 | 26398 | 6533914 | 79729014 | 3141 | TIMEOUT |
| `FAST_LEX_HKDT_WIT` | 43078.4 | 1.47x | 2898803 | 544212 | 91879242 | 644527918 | 87855 | MISMATCH |
| `FAST_LEX_LAZY_HKDT` | 37000.3 | 1.71x | 2898803 | 544212 | 91642868 | 644291544 | 87855 | MISMATCH |
| `IDEAL_DEF_H0_LIN` | 38533.5 | 1.65x | 2898803 | 1662634 | 41497616 | 835127797 | 87855 | MISMATCH |
| `IDEAL_DEF_H0_LAZY_HK` | 38858.1 | 1.63x | 2898803 | 1662634 | 41575936 | 835206117 | 87855 | MISMATCH |
| `OPEN_NORMSUM_DEF` | 70813.7 | 0.90x | 2674188 | 248502 | 71720264 | 1012763879 | 63181 | TIMEOUT |

## [MovingAI] MAI_dao_arena_M4_dh_K256 (M=4, maxK=8)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 61324.7 | 1.00x | 292344 | 0 | 3427172 | 97655144 | 3427 | TIMEOUT |
| `FAST_LEX_HKDT_WIT` | 62099.9 | 0.99x | 331648 | 0 | 3104531 | 107419893 | 3814 | TIMEOUT |
| `FAST_LEX_LAZY_HKDT` | 61928.0 | 0.99x | 308633 | 0 | 2970713 | 101436484 | 3578 | TIMEOUT |
| `IDEAL_DEF_H0_LIN` | 60377.9 | 1.02x | 337234 | 0 | 0 | 113206557 | 3886 | TIMEOUT |
| `IDEAL_DEF_H0_LAZY_HK` | 60539.7 | 1.01x | 349467 | 0 | 0 | 116594799 | 3979 | TIMEOUT |
| `OPEN_NORMSUM_DEF` | 60030.5 | 1.02x | 242157 | 0 | 0 | 67273145 | 0 | TIMEOUT |

## [Robotics] Robotics_uav_10x10x5_M4_apex_K0 (M=4, maxK=53)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 213.7 | 1.00x | 1820 | 91 | 464611 | 620700 | 189 | OK |
| `FAST_LEX_HKDT_WIT` | 315.0 | 0.68x | 1820 | 91 | 309904 | 465993 | 189 | OK |
| `FAST_LEX_LAZY_HKDT` | 177.9 | 1.20x | 1820 | 91 | 296826 | 452915 | 189 | OK |
| `IDEAL_DEF_H0_LIN` | 30.3 | 7.05x | 1820 | 330 | 105049 | 435641 | 189 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 65.3 | 3.27x | 1820 | 330 | 117829 | 448421 | 189 | OK |
| `OPEN_NORMSUM_DEF` | 64.6 | 3.31x | 1577 | 1427 | 249130 | 573703 | 42 | MISMATCH |

## [Robotics] Robotics_uav_10x10x5_M4_dh_K256 (M=4, maxK=17)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 304.3 | 1.00x | 3465 | 22 | 330959 | 679437 | 195 | OK |
| `FAST_LEX_HKDT_WIT` | 317.2 | 0.96x | 3465 | 22 | 235089 | 583567 | 195 | OK |
| `FAST_LEX_LAZY_HKDT` | 271.0 | 1.12x | 3465 | 22 | 234457 | 582935 | 195 | OK |
| `IDEAL_DEF_H0_LIN` | 89.9 | 3.38x | 3435 | 181 | 18769 | 583954 | 194 | MISMATCH |
| `IDEAL_DEF_H0_LAZY_HK` | 141.7 | 2.15x | 3435 | 181 | 19141 | 584326 | 194 | MISMATCH |
| `OPEN_NORMSUM_DEF` | 136.7 | 2.23x | 2932 | 2215 | 146203 | 711876 | 42 | MISMATCH |

## [Networks] RGG_n500_M4_apex_K0 (M=4, maxK=279)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 926.5 | 1.00x | 630 | 148 | 1558688 | 1766461 | 203 | OK |
| `FAST_LEX_HKDT_WIT` | 736.5 | 1.26x | 630 | 148 | 1201825 | 1409598 | 203 | OK |
| `FAST_LEX_LAZY_HKDT` | 585.5 | 1.58x | 630 | 148 | 1182038 | 1389811 | 203 | OK |
| `IDEAL_DEF_H0_LIN` | 254.2 | 3.64x | 630 | 562 | 377560 | 1077102 | 203 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 782.9 | 1.18x | 630 | 562 | 929691 | 1629233 | 203 | OK |
| `OPEN_NORMSUM_DEF` | 396.0 | 2.34x | 630 | 310 | 426754 | 1299762 | 203 | OK |

## [Networks] RGG_n500_M4_dh_K256 (M=4, maxK=230)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 33.3 | 1.00x | 1609 | 488 | 3171826 | 3795276 | 203 | OK |
| `FAST_LEX_HKDT_WIT` | 27.7 | 1.20x | 1609 | 488 | 2341588 | 2965038 | 203 | OK |
| `FAST_LEX_LAZY_HKDT` | 28.1 | 1.19x | 1609 | 488 | 2324572 | 2948022 | 203 | OK |
| `IDEAL_DEF_H0_LIN` | 17.9 | 1.86x | 1609 | 1512 | 798288 | 2167793 | 203 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 22.3 | 1.49x | 1609 | 1512 | 1507234 | 2876739 | 203 | OK |
| `OPEN_NORMSUM_DEF` | 18.0 | 1.85x | 1609 | 666 | 807602 | 1906096 | 203 | OK |

## [Networks] RGG_n500_M5_dh_K256 (M=5, maxK=256)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 738.0 | 1.00x | 6481 | 2620 | 191315192 | 200247684 | 811 | OK |
| `FAST_LEX_HKDT_WIT` | 253.8 | 2.91x | 6481 | 2620 | 11179156 | 14530061 | 811 | OK |
| `FAST_LEX_LAZY_HKDT` | 248.1 | 2.97x | 6481 | 2620 | 11074519 | 14425424 | 811 | OK |
| `IDEAL_DEF_H0_LIN` | 225.1 | 3.28x | 6481 | 8248 | 15357704 | 26182092 | 811 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 237.9 | 3.10x | 6481 | 8248 | 8446885 | 15260677 | 811 | OK |
| `OPEN_NORMSUM_DEF` | 236.5 | 3.12x | 6483 | 4650 | 17127750 | 34134344 | 811 | OK |

## [Networks] RGG_n2000_M4_dh_K256 (M=4, maxK=199)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 59203.7 | 1.00x | 674863 | 266728 | 1187467452 | 2366075564 | 9185 | OK |
| `FAST_LEX_HKDT_WIT` | 40750.7 | 1.45x | 674863 | 266728 | 324490131 | 1500969867 | 9185 | OK |
| `FAST_LEX_LAZY_HKDT` | 35950.9 | 1.65x | 674863 | 266728 | 324425065 | 1500904801 | 9185 | OK |
| `IDEAL_DEF_H0_LIN` | 31743.2 | 1.87x | 674863 | 327578 | 154129070 | 1521365659 | 9185 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 28758.4 | 2.06x | 674863 | 327578 | 114658056 | 1481894645 | 9185 | OK |
| `OPEN_NORMSUM_DEF` | 37278.6 | 1.59x | 674981 | 323916 | 188098968 | 1340551452 | 9185 | OK |


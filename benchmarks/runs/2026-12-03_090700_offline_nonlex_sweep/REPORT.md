# Offline Side-Quest Sweep Report

- Generated: `2026-12-03T18:07:25.489076`
- Total rows: `208`

## grid_10x10_d4_K10 (`v2_deferred_open`, M=4, maxK=10)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 101.2 | 1.00x | 22469 | 15589 | 4115883 | 9188005 | 5927 | OK |
| `FAST_LEX_HKDT` | 101.5 | 1.00x | 22469 | 15589 | 4115883 | 9188005 | 5927 | OK |
| `FAST_DEFERRED_IDEAL` | 101.1 | 1.00x | 22460 | 28775 | 1146153 | 6916154 | 5927 | OK |
| `FAST_DEF_IDEAL_HKDT` | 96.7 | 1.05x | 22460 | 28775 | 1146153 | 6916154 | 5927 | OK |
| `OPEN_SUM_HYBRID` | 1515.4 | 0.07x | 122905 | 315 | 9874623 | 32913528 | 12865 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 1643.4 | 0.06x | 122905 | 92959 | 8351441 | 34337724 | 12865 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 4919.2 | 0.02x | 319523 | 231824 | 35009733 | 99717531 | 17111 | MISMATCH |

## grid_10x10_d4_K10 (`v3_ideal_h0_norm`, M=4, maxK=10)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 122.4 | 1.00x | 22469 | 15589 | 4115883 | 9188005 | 5927 | OK |
| `FAST_LEX_HKDT_WIT` | 117.4 | 1.04x | 22469 | 15589 | 1594682 | 5620640 | 5927 | OK |
| `FAST_LEX_LAZY_HKDT` | 110.0 | 1.11x | 22469 | 15589 | 1594682 | 5620640 | 5927 | OK |
| `IDEAL_DEF_H0_LIN` | 89.4 | 1.37x | 22470 | 12765 | 584336 | 6695134 | 5927 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 88.2 | 1.39x | 22470 | 12765 | 584336 | 6695134 | 5927 | OK |
| `OPEN_NORMSUM_DEF` | 183.7 | 0.67x | 22467 | 8227 | 864245 | 7761982 | 5927 | OK |

## grid_10x10_d4_K50 (`v2_deferred_open`, M=4, maxK=50)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 292.3 | 1.00x | 32270 | 56739 | 12629121 | 20864318 | 8330 | OK |
| `FAST_LEX_HKDT` | 276.4 | 1.06x | 32270 | 56739 | 10728964 | 17361220 | 8330 | OK |
| `FAST_DEFERRED_IDEAL` | 216.0 | 1.35x | 32261 | 63308 | 4632150 | 16434324 | 8330 | OK |
| `FAST_DEF_IDEAL_HKDT` | 235.0 | 1.24x | 32261 | 63308 | 5190585 | 15937748 | 8330 | OK |
| `OPEN_SUM_HYBRID` | 1636.7 | 0.18x | 114259 | 775 | 22439019 | 46084825 | 15896 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 1718.8 | 0.17x | 114263 | 89517 | 19783769 | 46274188 | 15896 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 9735.6 | 0.03x | 425809 | 328233 | 108857692 | 201072606 | 21229 | MISMATCH |

## grid_10x10_d4_K50 (`v3_ideal_h0_norm`, M=4, maxK=50)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 273.9 | 1.00x | 32270 | 56739 | 12629121 | 20864318 | 8330 | OK |
| `FAST_LEX_HKDT_WIT` | 314.5 | 0.87x | 32270 | 56739 | 5478492 | 11674138 | 8330 | OK |
| `FAST_LEX_LAZY_HKDT` | 386.9 | 0.71x | 32270 | 56739 | 4687002 | 10877541 | 8330 | OK |
| `IDEAL_DEF_H0_LIN` | 264.0 | 1.04x | 32267 | 43325 | 3240510 | 15819830 | 8330 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 353.2 | 0.78x | 32267 | 43325 | 3796625 | 15288892 | 8330 | OK |
| `OPEN_NORMSUM_DEF` | 549.1 | 0.50x | 32275 | 27796 | 5292243 | 16786626 | 8331 | MISMATCH |

## grid_10x10_d4_K100 (`v2_deferred_open`, M=4, maxK=100)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 617.1 | 1.00x | 47704 | 92004 | 21041661 | 33744426 | 12673 | OK |
| `FAST_LEX_HKDT` | 721.5 | 0.86x | 47704 | 92004 | 15315294 | 26003370 | 12673 | OK |
| `FAST_DEFERRED_IDEAL` | 514.7 | 1.20x | 47694 | 100893 | 8730999 | 26129954 | 12673 | OK |
| `FAST_DEF_IDEAL_HKDT` | 619.1 | 1.00x | 47694 | 100893 | 6927145 | 22313975 | 12673 | OK |
| `OPEN_SUM_HYBRID` | 3390.1 | 0.18x | 143082 | 1554 | 47681181 | 77761159 | 20380 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 3384.1 | 0.18x | 143083 | 115731 | 40495644 | 74092344 | 20380 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 11383.2 | 0.05x | 467839 | 380489 | 165958633 | 268754668 | 26393 | MISMATCH |

## grid_10x10_d4_K100 (`v3_ideal_h0_norm`, M=4, maxK=100)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 420.1 | 1.00x | 47704 | 92004 | 21041661 | 33744426 | 12673 | OK |
| `FAST_LEX_HKDT_WIT` | 508.1 | 0.83x | 47704 | 92004 | 8739120 | 19062771 | 12673 | OK |
| `FAST_LEX_LAZY_HKDT` | 476.4 | 0.88x | 47704 | 92004 | 6753922 | 17111938 | 12673 | OK |
| `IDEAL_DEF_H0_LIN` | 334.8 | 1.25x | 47702 | 75001 | 7321360 | 26760935 | 12673 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 396.4 | 1.06x | 47702 | 75001 | 6165489 | 23138328 | 12673 | OK |
| `OPEN_NORMSUM_DEF` | 713.3 | 0.59x | 47714 | 50076 | 13636957 | 31938206 | 12673 | OK |

## grid_10x10_d4_Kmax (`v2_deferred_open`, M=4, maxK=38204)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 5969.2 | 1.00x | 167411 | 503823 | 206323883 | 248630721 | 38204 | OK |
| `FAST_LEX_HKDT` | 6883.6 | 0.87x | 167411 | 503823 | 137425622 | 177174277 | 38204 | OK |
| `FAST_DEFERRED_IDEAL` | 5698.5 | 1.05x | 167501 | 562487 | 181702690 | 258573679 | 38204 | OK |
| `FAST_DEF_IDEAL_HKDT` | 6099.8 | 0.98x | 167501 | 562487 | 132788747 | 206254803 | 38204 | OK |
| `OPEN_SUM_HYBRID` | 13238.0 | 0.45x | 167380 | 14545 | 547864090 | 588995757 | 38204 | OK |
| `OPEN_SUM_DEF_IDEAL` | 13865.9 | 0.43x | 167385 | 184775 | 556769916 | 604650353 | 38204 | OK |
| `OPEN_MAX_DEF_IDEAL` | 17173.4 | 0.35x | 202230 | 316463 | 707454253 | 769010696 | 38204 | OK |

## grid_10x10_d4_Kmax (`v3_ideal_h0_norm`, M=4, maxK=38204)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 5807.1 | 1.00x | 167411 | 503823 | 206323883 | 248630721 | 38204 | OK |
| `FAST_LEX_HKDT_WIT` | 6489.2 | 0.89x | 167411 | 503823 | 110735449 | 150397756 | 38204 | OK |
| `FAST_LEX_LAZY_HKDT` | 5776.2 | 1.01x | 167411 | 503823 | 101812880 | 142011918 | 38204 | OK |
| `IDEAL_DEF_H0_LIN` | 5197.4 | 1.12x | 167400 | 501696 | 177569187 | 257199355 | 38204 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 7000.4 | 0.83x | 167400 | 501696 | 146890415 | 225626221 | 38204 | OK |
| `OPEN_NORMSUM_DEF` | 18271.8 | 0.32x | 167384 | 111503 | 597412442 | 654281695 | 38204 | OK |

## grid_25x25_M3_K16 (`v2_deferred_open`, M=3, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 817.1 | 1.00x | 140925 | 178557 | 41709618 | 81388085 | 4840 | OK |
| `FAST_LEX_HKDT` | 882.0 | 0.93x | 140925 | 178557 | 55469162 | 95147629 | 4840 | OK |
| `FAST_DEFERRED_IDEAL` | 841.9 | 0.97x | 140924 | 456752 | 32449701 | 94348998 | 4840 | OK |
| `FAST_DEF_IDEAL_HKDT` | 841.1 | 0.97x | 140924 | 456752 | 45245991 | 107145288 | 4840 | OK |
| `OPEN_SUM_HYBRID` | 1114.1 | 0.73x | 143325 | 25272 | 23675988 | 76113458 | 4840 | OK |
| `OPEN_SUM_DEF_IDEAL` | 1290.5 | 0.63x | 143324 | 360992 | 19238986 | 82402511 | 4840 | OK |
| `OPEN_MAX_DEF_IDEAL` | 1509.3 | 0.54x | 175755 | 420482 | 22066534 | 94599351 | 4840 | OK |

## grid_25x25_M3_K16 (`v3_ideal_h0_norm`, M=3, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 823.9 | 1.00x | 140925 | 178557 | 41709618 | 81388085 | 4840 | OK |
| `FAST_LEX_HKDT_WIT` | 823.4 | 1.00x | 140925 | 178557 | 46240643 | 85919110 | 4840 | OK |
| `FAST_LEX_LAZY_HKDT` | 1094.2 | 0.75x | 140925 | 178557 | 41921150 | 81599617 | 4840 | OK |
| `IDEAL_DEF_H0_LIN` | 984.2 | 0.84x | 140926 | 397084 | 28251858 | 110441418 | 4840 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 1052.7 | 0.78x | 140926 | 397084 | 35348468 | 117538028 | 4840 | OK |
| `OPEN_NORMSUM_DEF` | 1497.7 | 0.55x | 143319 | 74806 | 14104696 | 72528442 | 4840 | OK |

## grid_25x25_M3_Kmax (`v2_deferred_open`, M=3, maxK=5289)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 730.4 | 1.00x | 61017 | 89784 | 125720198 | 143054698 | 4840 | OK |
| `FAST_LEX_HKDT` | 800.1 | 0.91x | 61017 | 89784 | 175968778 | 193303278 | 4840 | OK |
| `FAST_DEFERRED_IDEAL` | 587.8 | 1.24x | 61017 | 209820 | 104499809 | 131313889 | 4840 | OK |
| `FAST_DEF_IDEAL_HKDT` | 756.3 | 0.97x | 61017 | 209820 | 160566263 | 187380343 | 4840 | OK |
| `OPEN_SUM_HYBRID` | 2917.6 | 0.25x | 61017 | 11572 | 181690130 | 202301345 | 4840 | OK |
| `OPEN_SUM_DEF_IDEAL` | 3012.4 | 0.24x | 61017 | 131050 | 166309610 | 193514885 | 4840 | OK |
| `OPEN_MAX_DEF_IDEAL` | 3404.9 | 0.21x | 92518 | 204287 | 174471948 | 211178520 | 4840 | OK |

## grid_25x25_M3_Kmax (`v3_ideal_h0_norm`, M=3, maxK=5289)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 818.1 | 1.00x | 61017 | 89784 | 125720198 | 143054698 | 4840 | OK |
| `FAST_LEX_HKDT_WIT` | 848.2 | 0.96x | 61017 | 89784 | 161214555 | 178549055 | 4840 | OK |
| `FAST_LEX_LAZY_HKDT` | 784.5 | 1.04x | 61017 | 89784 | 114191164 | 131525664 | 4840 | OK |
| `IDEAL_DEF_H0_LIN` | 743.7 | 1.10x | 61017 | 195336 | 101065580 | 138552494 | 4840 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 878.2 | 0.93x | 61017 | 195336 | 118837816 | 156324730 | 4840 | OK |
| `OPEN_NORMSUM_DEF` | 2876.5 | 0.28x | 61017 | 53338 | 154639976 | 179290485 | 4840 | OK |

## grid_16x16_M4_K16 (`v2_deferred_open`, M=4, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 830.9 | 1.00x | 109015 | 66616 | 10840110 | 45929978 | 10637 | OK |
| `FAST_LEX_HKDT` | 855.0 | 0.97x | 109015 | 66616 | 10874110 | 45655988 | 10637 | OK |
| `FAST_DEFERRED_IDEAL` | 1014.2 | 0.82x | 109015 | 255114 | 8477755 | 56045253 | 10637 | OK |
| `FAST_DEF_IDEAL_HKDT` | 1066.9 | 0.78x | 109015 | 255114 | 8933652 | 56420839 | 10637 | OK |
| `OPEN_SUM_HYBRID` | 1489.4 | 0.56x | 109540 | 5204 | 20518126 | 55826905 | 10637 | OK |
| `OPEN_SUM_DEF_IDEAL` | 1656.2 | 0.50x | 109540 | 193482 | 16333101 | 61765531 | 10637 | OK |
| `OPEN_MAX_DEF_IDEAL` | 1963.0 | 0.42x | 131121 | 245319 | 19868643 | 67991336 | 10637 | OK |

## grid_16x16_M4_K16 (`v3_ideal_h0_norm`, M=4, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 975.8 | 1.00x | 109015 | 66616 | 10840110 | 45929978 | 10637 | OK |
| `FAST_LEX_HKDT_WIT` | 972.9 | 1.00x | 109015 | 66616 | 6583602 | 40612910 | 10637 | OK |
| `FAST_LEX_LAZY_HKDT` | 934.7 | 1.04x | 109015 | 66616 | 6457891 | 40481607 | 10637 | OK |
| `IDEAL_DEF_H0_LIN` | 966.7 | 1.01x | 109015 | 224480 | 6410414 | 55191175 | 10637 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 987.4 | 0.99x | 109015 | 224480 | 6859921 | 55640682 | 10637 | OK |
| `OPEN_NORMSUM_DEF` | 1468.5 | 0.66x | 109536 | 19868 | 10705142 | 54555897 | 10637 | OK |

## grid_16x16_M4_Kmax (`v2_deferred_open`, M=4, maxK=10637)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 1183.0 | 1.00x | 85051 | 40106 | 119009884 | 171529515 | 10637 | OK |
| `FAST_LEX_HKDT` | 1312.6 | 0.90x | 85051 | 40106 | 33276062 | 58680729 | 10637 | OK |
| `FAST_DEFERRED_IDEAL` | 1124.5 | 1.05x | 85051 | 182616 | 58742218 | 111517953 | 10637 | OK |
| `FAST_DEF_IDEAL_HKDT` | 1296.1 | 0.91x | 85051 | 182616 | 33707075 | 69330685 | 10637 | OK |
| `OPEN_SUM_HYBRID` | 1773.7 | 0.67x | 85051 | 3106 | 70683168 | 98424875 | 10637 | OK |
| `OPEN_SUM_DEF_IDEAL` | 2186.3 | 0.54x | 85051 | 135920 | 62189314 | 98836564 | 10637 | OK |
| `OPEN_MAX_DEF_IDEAL` | 2463.5 | 0.48x | 111002 | 190193 | 66064273 | 106024484 | 10637 | OK |

## grid_16x16_M4_Kmax (`v3_ideal_h0_norm`, M=4, maxK=10637)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 1358.3 | 1.00x | 85051 | 40106 | 119009884 | 171529515 | 10637 | OK |
| `FAST_LEX_HKDT_WIT` | 1466.3 | 0.93x | 85051 | 40106 | 25422346 | 50599855 | 10637 | OK |
| `FAST_LEX_LAZY_HKDT` | 1324.7 | 1.03x | 85051 | 40106 | 23492738 | 49339881 | 10637 | OK |
| `IDEAL_DEF_H0_LIN` | 1287.1 | 1.06x | 85051 | 168610 | 41745102 | 95013802 | 10637 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 1389.5 | 0.98x | 85051 | 168610 | 29898507 | 68859397 | 10637 | OK |
| `OPEN_NORMSUM_DEF` | 1955.1 | 0.69x | 85051 | 20996 | 54134464 | 88579788 | 10637 | OK |

## grid_8x8_M5_Kmax (`v2_deferred_open`, M=5, maxK=643)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 12.2 | 1.00x | 3188 | 454 | 398170 | 1289292 | 643 | OK |
| `FAST_LEX_HKDT` | 12.3 | 0.99x | 3188 | 454 | 408458 | 1270872 | 643 | OK |
| `FAST_DEFERRED_IDEAL` | 11.6 | 1.05x | 3188 | 3628 | 229987 | 1279673 | 643 | OK |
| `FAST_DEF_IDEAL_HKDT` | 12.6 | 0.97x | 3188 | 3628 | 241193 | 1286903 | 643 | OK |
| `OPEN_SUM_HYBRID` | 13.0 | 0.94x | 3188 | 10 | 337464 | 1375270 | 643 | OK |
| `OPEN_SUM_DEF_IDEAL` | 14.0 | 0.87x | 3188 | 3266 | 200793 | 1469194 | 643 | OK |
| `OPEN_MAX_DEF_IDEAL` | 15.2 | 0.80x | 3492 | 3582 | 206536 | 1541209 | 643 | OK |

## grid_8x8_M5_Kmax (`v3_ideal_h0_norm`, M=5, maxK=643)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 12.8 | 1.00x | 3188 | 454 | 398170 | 1289292 | 643 | OK |
| `FAST_LEX_HKDT_WIT` | 17.6 | 0.73x | 3188 | 454 | 323086 | 1128698 | 643 | OK |
| `FAST_LEX_LAZY_HKDT` | 12.2 | 1.05x | 3188 | 454 | 298017 | 1105698 | 643 | OK |
| `IDEAL_DEF_H0_LIN` | 11.6 | 1.10x | 3188 | 850 | 56164 | 1202689 | 643 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 11.3 | 1.13x | 3188 | 850 | 56861 | 1208331 | 643 | OK |
| `OPEN_NORMSUM_DEF` | 12.4 | 1.03x | 3188 | 234 | 24496 | 1324841 | 643 | OK |

## grid_10x10_M5_mid (`v2_deferred_open`, M=5, maxK=197)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 2.8 | 1.00x | 943 | 126 | 60022 | 162153 | 197 | OK |
| `FAST_LEX_HKDT` | 3.0 | 0.93x | 943 | 126 | 67392 | 169523 | 197 | OK |
| `FAST_DEFERRED_IDEAL` | 2.5 | 1.12x | 943 | 1040 | 40234 | 160284 | 197 | OK |
| `FAST_DEF_IDEAL_HKDT` | 2.7 | 1.04x | 943 | 1040 | 48530 | 168580 | 197 | OK |
| `OPEN_SUM_HYBRID` | 2.7 | 1.04x | 943 | 2 | 182318 | 477256 | 197 | OK |
| `OPEN_SUM_DEF_IDEAL` | 3.4 | 0.82x | 943 | 962 | 102836 | 439699 | 197 | OK |
| `OPEN_MAX_DEF_IDEAL` | 3.6 | 0.78x | 1034 | 1076 | 130718 | 534171 | 197 | OK |

## grid_10x10_M5_mid (`v3_ideal_h0_norm`, M=5, maxK=197)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 2.8 | 1.00x | 943 | 126 | 60022 | 162153 | 197 | OK |
| `FAST_LEX_HKDT_WIT` | 3.0 | 0.93x | 943 | 126 | 59868 | 161999 | 197 | OK |
| `FAST_LEX_LAZY_HKDT` | 3.2 | 0.87x | 943 | 126 | 54372 | 156503 | 197 | OK |
| `IDEAL_DEF_H0_LIN` | 2.0 | 1.40x | 943 | 442 | 15404 | 166482 | 197 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 2.1 | 1.33x | 943 | 442 | 15568 | 166646 | 197 | OK |
| `OPEN_NORMSUM_DEF` | 3.1 | 0.90x | 943 | 26 | 11830 | 436820 | 197 | OK |

## grid_10x10_M5_anti (`v2_deferred_open`, M=5, maxK=2532)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 75.4 | 1.00x | 13305 | 3364 | 1704904 | 5767516 | 2532 | OK |
| `FAST_LEX_HKDT` | 87.5 | 0.86x | 13305 | 3364 | 1944668 | 5619222 | 2532 | OK |
| `FAST_DEFERRED_IDEAL` | 74.2 | 1.02x | 13305 | 16384 | 999487 | 5888833 | 2532 | OK |
| `FAST_DEF_IDEAL_HKDT` | 86.0 | 0.88x | 13305 | 16384 | 1667654 | 6466665 | 2532 | OK |
| `OPEN_SUM_HYBRID` | 110.3 | 0.68x | 13305 | 84 | 2128976 | 6966247 | 2532 | OK |
| `OPEN_SUM_DEF_IDEAL` | 110.9 | 0.68x | 13305 | 13504 | 1706056 | 7506180 | 2532 | OK |
| `OPEN_MAX_DEF_IDEAL` | 114.1 | 0.66x | 15304 | 16341 | 1649696 | 7914508 | 2532 | OK |

## grid_10x10_M5_anti (`v3_ideal_h0_norm`, M=5, maxK=2532)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 76.0 | 1.00x | 13305 | 3364 | 1704904 | 5767516 | 2532 | OK |
| `FAST_LEX_HKDT_WIT` | 84.1 | 0.90x | 13305 | 3364 | 1534435 | 5150493 | 2532 | OK |
| `FAST_LEX_LAZY_HKDT` | 82.7 | 0.92x | 13305 | 3364 | 1242498 | 4935027 | 2532 | OK |
| `IDEAL_DEF_H0_LIN` | 69.5 | 1.09x | 13305 | 8690 | 600688 | 5776899 | 2532 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 67.5 | 1.13x | 13305 | 8690 | 665970 | 5825364 | 2532 | OK |
| `OPEN_NORMSUM_DEF` | 106.0 | 0.72x | 13305 | 3220 | 926664 | 6938458 | 2532 | OK |

## grid_10x10_M6_mid (`v2_deferred_open`, M=6, maxK=538)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 10.9 | 1.00x | 2227 | 140 | 302696 | 1026300 | 538 | OK |
| `FAST_LEX_HKDT` | 11.0 | 0.99x | 2227 | 140 | 291766 | 973673 | 538 | OK |
| `FAST_DEFERRED_IDEAL` | 8.2 | 1.33x | 2227 | 1648 | 124230 | 780312 | 538 | OK |
| `FAST_DEF_IDEAL_HKDT` | 8.9 | 1.22x | 2227 | 1648 | 128553 | 776721 | 538 | OK |
| `OPEN_SUM_HYBRID` | 8.7 | 1.25x | 2227 | 4 | 279564 | 983252 | 538 | OK |
| `OPEN_SUM_DEF_IDEAL` | 9.9 | 1.10x | 2227 | 1620 | 128167 | 922716 | 538 | OK |
| `OPEN_MAX_DEF_IDEAL` | 9.4 | 1.16x | 2346 | 1666 | 130442 | 949607 | 538 | OK |

## grid_10x10_M6_mid (`v3_ideal_h0_norm`, M=6, maxK=538)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 9.3 | 1.00x | 2227 | 140 | 302696 | 1026300 | 538 | OK |
| `FAST_LEX_HKDT_WIT` | 9.8 | 0.95x | 2227 | 140 | 191043 | 757647 | 538 | OK |
| `FAST_LEX_LAZY_HKDT` | 8.8 | 1.06x | 2227 | 140 | 185034 | 773400 | 538 | OK |
| `IDEAL_DEF_H0_LIN` | 7.7 | 1.21x | 2227 | 500 | 24500 | 805836 | 538 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 7.4 | 1.26x | 2227 | 500 | 24568 | 805904 | 538 | OK |
| `OPEN_NORMSUM_DEF` | 9.0 | 1.03x | 2227 | 38 | 6362 | 895448 | 538 | OK |

## grid_10x10_M6_anti (`v2_deferred_open`, M=6, maxK=9153)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 338.4 | 1.00x | 40449 | 6796 | 2824054 | 13617077 | 9153 | OK |
| `FAST_LEX_HKDT` | 362.6 | 0.93x | 40449 | 6796 | 3319440 | 13954563 | 9153 | OK |
| `FAST_DEFERRED_IDEAL` | 357.6 | 0.95x | 40449 | 43986 | 2453398 | 16219894 | 9153 | OK |
| `FAST_DEF_IDEAL_HKDT` | 383.8 | 0.88x | 40449 | 43986 | 3267780 | 17066200 | 9153 | OK |
| `OPEN_SUM_HYBRID` | 575.5 | 0.59x | 40449 | 244 | 8318308 | 23984414 | 9153 | OK |
| `OPEN_SUM_DEF_IDEAL` | 587.1 | 0.58x | 40449 | 38952 | 6369552 | 25325159 | 9153 | OK |
| `OPEN_MAX_DEF_IDEAL` | 612.9 | 0.55x | 45430 | 43065 | 5267076 | 22844167 | 9153 | OK |

## grid_10x10_M6_anti (`v3_ideal_h0_norm`, M=6, maxK=9153)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 345.6 | 1.00x | 40449 | 6796 | 2824054 | 13617077 | 9153 | OK |
| `FAST_LEX_HKDT_WIT` | 377.0 | 0.92x | 40449 | 6796 | 2811285 | 13423176 | 9153 | OK |
| `FAST_LEX_LAZY_HKDT` | 346.4 | 1.00x | 40449 | 6796 | 2430606 | 13075894 | 9153 | OK |
| `IDEAL_DEF_H0_LIN` | 304.6 | 1.13x | 40449 | 17248 | 1100282 | 16079718 | 9153 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 313.5 | 1.10x | 40449 | 17248 | 1300430 | 16279866 | 9153 | OK |
| `OPEN_NORMSUM_DEF` | 578.6 | 0.60x | 40449 | 12052 | 2738130 | 24540001 | 9153 | OK |

## Chicago_M5_apex_K16 (`v2_deferred_open`, M=5, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 597.7 | 1.00x | 65162 | 23071 | 21293059 | 42121392 | 6017 | OK |
| `FAST_LEX_HKDT` | 589.7 | 1.01x | 65162 | 23071 | 20171419 | 40999752 | 6017 | OK |
| `FAST_DEFERRED_IDEAL` | 588.3 | 1.02x | 65162 | 105347 | 15529673 | 47694007 | 6017 | OK |
| `FAST_DEF_IDEAL_HKDT` | 572.9 | 1.04x | 65162 | 105347 | 15400242 | 47564576 | 6017 | OK |
| `OPEN_SUM_HYBRID` | 469.9 | 1.27x | 52380 | 14421 | 24916482 | 49272824 | 2775 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 532.5 | 1.12x | 52380 | 116090 | 18374419 | 53884399 | 2775 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 708.5 | 0.84x | 67775 | 141186 | 21603478 | 60017663 | 4820 | MISMATCH |

## Chicago_M5_apex_K16 (`v3_ideal_h0_norm`, M=5, maxK=16)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 604.0 | 1.00x | 65162 | 23071 | 21293059 | 42121392 | 6017 | OK |
| `FAST_LEX_HKDT_WIT` | 467.9 | 1.29x | 65162 | 23071 | 9995604 | 30473435 | 6017 | OK |
| `FAST_LEX_LAZY_HKDT` | 475.7 | 1.27x | 65162 | 23071 | 9920993 | 30398824 | 6017 | OK |
| `IDEAL_DEF_H0_LIN` | 565.4 | 1.07x | 65162 | 64222 | 12906072 | 45650780 | 6017 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 578.9 | 1.04x | 65162 | 64222 | 12689161 | 45433869 | 6017 | OK |
| `OPEN_NORMSUM_DEF` | 685.4 | 0.88x | 52237 | 23724 | 9979987 | 40540106 | 3040 | MISMATCH |

## Chicago_M5_apex_max (`v2_deferred_open`, M=5, maxK=4148)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 397.8 | 1.00x | 21456 | 14497 | 18725081 | 23430419 | 4839 | OK |
| `FAST_LEX_HKDT` | 334.4 | 1.19x | 21456 | 14497 | 9071242 | 13567354 | 4839 | OK |
| `FAST_DEFERRED_IDEAL` | 332.6 | 1.20x | 21456 | 23266 | 14498111 | 21070858 | 4839 | OK |
| `FAST_DEF_IDEAL_HKDT` | 291.8 | 1.36x | 21456 | 23266 | 6116194 | 12619419 | 4839 | OK |
| `OPEN_SUM_HYBRID` | 264.1 | 1.51x | 9149 | 3597 | 16709845 | 19539754 | 1768 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 220.6 | 1.80x | 9149 | 13256 | 12970547 | 16975838 | 1768 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 366.8 | 1.08x | 21377 | 26166 | 17814688 | 25097947 | 3829 | MISMATCH |

## Chicago_M5_apex_max (`v3_ideal_h0_norm`, M=5, maxK=4148)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 409.7 | 1.00x | 21456 | 14497 | 18725081 | 23430419 | 4839 | OK |
| `FAST_LEX_HKDT_WIT` | 297.4 | 1.38x | 21456 | 14497 | 6194321 | 10633852 | 4839 | OK |
| `FAST_LEX_LAZY_HKDT` | 263.0 | 1.56x | 21456 | 14497 | 4799993 | 9288123 | 4839 | OK |
| `IDEAL_DEF_H0_LIN` | 285.9 | 1.43x | 21456 | 12851 | 13060864 | 19788582 | 4839 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 263.3 | 1.56x | 21456 | 12851 | 7435563 | 14255833 | 4839 | OK |
| `OPEN_NORMSUM_DEF` | 211.3 | 1.94x | 10454 | 3224 | 8587490 | 12462640 | 1973 | MISMATCH |

## Chicago_M5_dh_K256 (`v2_deferred_open`, M=5, maxK=255)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 3589.9 | 1.00x | 353929 | 18802 | 113389567 | 212713825 | 29683 | OK |
| `FAST_LEX_HKDT` | 2979.8 | 1.20x | 353929 | 18802 | 71940131 | 171264389 | 29683 | OK |
| `FAST_DEFERRED_IDEAL` | 3303.1 | 1.09x | 353929 | 314534 | 49323005 | 193491941 | 29683 | OK |
| `FAST_DEF_IDEAL_HKDT` | 3249.7 | 1.10x | 353929 | 314534 | 36011615 | 180180551 | 29683 | OK |
| `OPEN_SUM_HYBRID` | 3827.1 | 0.94x | 325440 | 13649 | 113637391 | 222319602 | 17453 | MISMATCH |
| `OPEN_SUM_DEF_IDEAL` | 4612.1 | 0.78x | 325440 | 337586 | 53050500 | 198187392 | 17453 | MISMATCH |
| `OPEN_MAX_DEF_IDEAL` | 3995.9 | 0.90x | 353323 | 355891 | 51762058 | 190861348 | 21705 | MISMATCH |

## Chicago_M5_dh_K256 (`v3_ideal_h0_norm`, M=5, maxK=255)

| Mode | Time (ms) | Speedup vs LexLin | Exp | Reins | CmpChooseH | CmpTotal | |P*| | Exact |
| :--- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | :---: |
| `FAST_LEX_LINEAR` | 3605.5 | 1.00x | 353929 | 18802 | 113389567 | 212713825 | 29683 | OK |
| `FAST_LEX_HKDT_WIT` | 2509.3 | 1.44x | 353929 | 18802 | 35568733 | 134668926 | 29683 | OK |
| `FAST_LEX_LAZY_HKDT` | 2417.4 | 1.49x | 353929 | 18802 | 34589008 | 133689201 | 29683 | OK |
| `IDEAL_DEF_H0_LIN` | 2390.1 | 1.51x | 353929 | 101285 | 37027509 | 176381791 | 29683 | OK |
| `IDEAL_DEF_H0_LAZY_HK` | 2199.7 | 1.64x | 353929 | 101285 | 24886593 | 164240875 | 29683 | OK |
| `OPEN_NORMSUM_DEF` | 4548.9 | 0.79x | 341407 | 34317 | 34667717 | 175272922 | 18681 | MISMATCH |


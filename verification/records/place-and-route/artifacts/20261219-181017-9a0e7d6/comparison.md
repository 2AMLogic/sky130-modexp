# Corner comparison: this record against `20260816-072918-d8eafca`

Written by `corner-comparison.py` from `corner-sweep-results.json` here and the
predecessor's artifact of the same name. Numbers are compared at the precision the
predecessor reported (WNS, TNS 0.001; Fmax 0.01; utilization 0.01 %; power 0.0001 mW;
counts exactly). A corner is **moved** when any metric differs at that precision.
No sweep-specific tolerance exists, so every difference is a disclosure trigger.

## WNS (ns)

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 4.501 | 5.273 | +0.772 |
| `ff_100C_1v95` | 5.741 | 6.057 | +0.316 |
| `ff_n40C_1v56` | 3.659 | 3.949 | +0.290 |
| `ff_n40C_1v65` | 4.259 | 4.787 | +0.528 |
| `ff_n40C_1v76` | 4.638 | 5.120 | +0.482 |
| `ff_n40C_1v95` | 5.627 | 5.977 | +0.350 |
| `ff_n40C_1v95_ccsnoise` | 5.627 | 5.977 | +0.350 |
| `tt_025C_1v80` | 3.334 | 3.908 | +0.574 |
| `tt_100C_1v80` | 3.524 | 4.276 | +0.752 |
| `ss_100C_1v40` | -3.891 | -3.032 | +0.859 |
| `ss_100C_1v60` | -0.340 | -0.019 | +0.321 |
| `ss_n40C_1v28` | -30.562 | -25.430 | +5.132 |
| `ss_n40C_1v35` | -17.380 | -13.609 | +3.771 |
| `ss_n40C_1v40` | -11.957 | -9.168 | +2.789 |
| `ss_n40C_1v44` | -8.839 | -6.589 | +2.250 |
| `ss_n40C_1v60` | -2.124 | -0.493 | +1.631 |
| `ss_n40C_1v60_ccsnoise` | -2.124 | -0.493 | +1.631 |
| `ss_n40C_1v76` | -0.189 | 0.703 | +0.892 |

## TNS (ns)

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 0.000 | 0.000 | +0.000 |
| `ff_100C_1v95` | 0.000 | 0.000 | +0.000 |
| `ff_n40C_1v56` | 0.000 | 0.000 | +0.000 |
| `ff_n40C_1v65` | 0.000 | 0.000 | +0.000 |
| `ff_n40C_1v76` | 0.000 | 0.000 | +0.000 |
| `ff_n40C_1v95` | 0.000 | 0.000 | +0.000 |
| `ff_n40C_1v95_ccsnoise` | 0.000 | 0.000 | +0.000 |
| `tt_025C_1v80` | 0.000 | 0.000 | +0.000 |
| `tt_100C_1v80` | 0.000 | 0.000 | +0.000 |
| `ss_100C_1v40` | -60.575 | -46.332 | +14.243 |
| `ss_100C_1v60` | -4.194 | -0.073 | +4.121 |
| `ss_n40C_1v28` | -556.070 | -455.520 | +100.550 |
| `ss_n40C_1v35` | -294.760 | -214.201 | +80.559 |
| `ss_n40C_1v40` | -186.934 | -143.732 | +43.202 |
| `ss_n40C_1v44` | -138.310 | -102.030 | +36.280 |
| `ss_n40C_1v60` | -31.673 | -5.676 | +25.997 |
| `ss_n40C_1v60_ccsnoise` | -31.673 | -5.676 | +25.997 |
| `ss_n40C_1v76` | -0.979 | 0.000 | +0.979 |

## Fmax (MHz)

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 181.84 | 211.57 | +29.73 |
| `ff_100C_1v95` | 234.80 | 253.61 | +18.81 |
| `ff_n40C_1v56` | 157.70 | 165.27 | +7.57 |
| `ff_n40C_1v65` | 174.19 | 191.81 | +17.62 |
| `ff_n40C_1v76` | 186.49 | 204.93 | +18.44 |
| `ff_n40C_1v95` | 228.67 | 248.60 | +19.93 |
| `ff_n40C_1v95_ccsnoise` | 228.67 | 248.60 | +19.93 |
| `tt_025C_1v80` | 150.02 | 164.14 | +14.12 |
| `tt_100C_1v80` | 154.41 | 174.70 | +20.29 |
| `ss_100C_1v40` | 71.99 | 76.73 | +4.74 |
| `ss_100C_1v60` | 96.72 | 99.81 | +3.09 |
| `ss_n40C_1v28` | 24.65 | 28.22 | +3.57 |
| `ss_n40C_1v35` | 36.52 | 42.36 | +5.84 |
| `ss_n40C_1v40` | 45.54 | 52.17 | +6.63 |
| `ss_n40C_1v44` | 53.08 | 60.28 | +7.20 |
| `ss_n40C_1v60` | 82.48 | 95.30 | +12.82 |
| `ss_n40C_1v60_ccsnoise` | 82.48 | 95.30 | +12.82 |
| `ss_n40C_1v76` | 98.15 | 107.57 | +9.42 |

## Setup viol.

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 0 | 0 | 0 |
| `ff_100C_1v95` | 0 | 0 | 0 |
| `ff_n40C_1v56` | 0 | 0 | 0 |
| `ff_n40C_1v65` | 0 | 0 | 0 |
| `ff_n40C_1v76` | 0 | 0 | 0 |
| `ff_n40C_1v95` | 0 | 0 | 0 |
| `ff_n40C_1v95_ccsnoise` | 0 | 0 | 0 |
| `tt_025C_1v80` | 0 | 0 | 0 |
| `tt_100C_1v80` | 0 | 0 | 0 |
| `ss_100C_1v40` | 16 | 16 | 0 |
| `ss_100C_1v60` | 16 | 5 | -11 |
| `ss_n40C_1v28` | 96 | 90 | -6 |
| `ss_n40C_1v35` | 69 | 16 | -53 |
| `ss_n40C_1v40` | 17 | 16 | -1 |
| `ss_n40C_1v44` | 16 | 16 | 0 |
| `ss_n40C_1v60` | 16 | 16 | 0 |
| `ss_n40C_1v60_ccsnoise` | 16 | 16 | 0 |
| `ss_n40C_1v76` | 9 | 0 | -9 |

## Hold viol.

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 0 | 0 | 0 |
| `ff_100C_1v95` | 0 | 0 | 0 |
| `ff_n40C_1v56` | 0 | 0 | 0 |
| `ff_n40C_1v65` | 0 | 0 | 0 |
| `ff_n40C_1v76` | 0 | 0 | 0 |
| `ff_n40C_1v95` | 0 | 0 | 0 |
| `ff_n40C_1v95_ccsnoise` | 0 | 0 | 0 |
| `tt_025C_1v80` | 0 | 0 | 0 |
| `tt_100C_1v80` | 0 | 0 | 0 |
| `ss_100C_1v40` | 0 | 0 | 0 |
| `ss_100C_1v60` | 0 | 0 | 0 |
| `ss_n40C_1v28` | 0 | 0 | 0 |
| `ss_n40C_1v35` | 0 | 0 | 0 |
| `ss_n40C_1v40` | 0 | 0 | 0 |
| `ss_n40C_1v44` | 0 | 0 | 0 |
| `ss_n40C_1v60` | 0 | 0 | 0 |
| `ss_n40C_1v60_ccsnoise` | 0 | 0 | 0 |
| `ss_n40C_1v76` | 0 | 0 | 0 |

## Utilization

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 58.82 | 59.51 | +0.69 |
| `ff_100C_1v95` | 58.65 | 60.00 | +1.35 |
| `ff_n40C_1v56` | 59.50 | 59.81 | +0.31 |
| `ff_n40C_1v65` | 59.36 | 59.64 | +0.28 |
| `ff_n40C_1v76` | 58.81 | 59.72 | +0.91 |
| `ff_n40C_1v95` | 58.77 | 59.49 | +0.72 |
| `ff_n40C_1v95_ccsnoise` | 58.77 | 59.49 | +0.72 |
| `tt_025C_1v80` | 59.23 | 59.94 | +0.71 |
| `tt_100C_1v80` | 58.99 | 59.74 | +0.75 |
| `ss_100C_1v40` | 63.47 | 68.27 | +4.80 |
| `ss_100C_1v60` | 61.35 | 61.89 | +0.54 |
| `ss_n40C_1v28` | 67.21 | 75.58 | +8.37 |
| `ss_n40C_1v35` | 62.72 | 69.69 | +6.97 |
| `ss_n40C_1v40` | 63.43 | 69.26 | +5.83 |
| `ss_n40C_1v44` | 63.07 | 68.32 | +5.25 |
| `ss_n40C_1v60` | 62.96 | 66.98 | +4.02 |
| `ss_n40C_1v60_ccsnoise` | 62.96 | 66.98 | +4.02 |
| `ss_n40C_1v76` | 59.70 | 59.71 | +0.01 |

## Power (mW)

| Corner | Predecessor | This record | Delta |
| --- | --- | --- | --- |
| `ff_100C_1v65` | 0.7102 | 0.7414 | +0.0312 |
| `ff_100C_1v95` | 0.9992 | 1.1533 | +0.1541 |
| `ff_n40C_1v56` | 0.6510 | 0.6579 | +0.0069 |
| `ff_n40C_1v65` | 0.7311 | 0.7247 | -0.0064 |
| `ff_n40C_1v76` | 0.7822 | 0.8224 | +0.0402 |
| `ff_n40C_1v95` | 0.9638 | 1.0289 | +0.0651 |
| `ff_n40C_1v95_ccsnoise` | 0.9638 | 1.0289 | +0.0651 |
| `tt_025C_1v80` | 0.8630 | 0.9249 | +0.0619 |
| `tt_100C_1v80` | 0.8471 | 0.9242 | +0.0771 |
| `ss_100C_1v40` | 0.5361 | 0.5593 | +0.0232 |
| `ss_100C_1v60` | 0.7022 | 0.7110 | +0.0088 |
| `ss_n40C_1v28` | 0.3075 | 0.2734 | -0.0341 |
| `ss_n40C_1v35` | 0.3940 | 0.3738 | -0.0202 |
| `ss_n40C_1v40` | 0.4673 | 0.4730 | +0.0057 |
| `ss_n40C_1v44` | 0.5247 | 0.5036 | -0.0211 |
| `ss_n40C_1v60` | 0.6811 | 0.7294 | +0.0483 |
| `ss_n40C_1v60_ccsnoise` | 0.6811 | 0.7294 | +0.0483 |
| `ss_n40C_1v76` | 0.8407 | 0.8056 | -0.0351 |

## Movement

| Corner | Moved | Metrics that differ |
| --- | --- | --- |
| `ff_100C_1v65` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_100C_1v95` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_n40C_1v56` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_n40C_1v65` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_n40C_1v76` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_n40C_1v95` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ff_n40C_1v95_ccsnoise` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `tt_025C_1v80` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `tt_100C_1v80` | yes | WNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ss_100C_1v40` | yes | WNS (ns), TNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ss_100C_1v60` | yes | WNS (ns), TNS (ns), Fmax (MHz), Setup viol., Utilization, Power (mW) |
| `ss_n40C_1v28` | yes | WNS (ns), TNS (ns), Fmax (MHz), Setup viol., Utilization, Power (mW) |
| `ss_n40C_1v35` | yes | WNS (ns), TNS (ns), Fmax (MHz), Setup viol., Utilization, Power (mW) |
| `ss_n40C_1v40` | yes | WNS (ns), TNS (ns), Fmax (MHz), Setup viol., Utilization, Power (mW) |
| `ss_n40C_1v44` | yes | WNS (ns), TNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ss_n40C_1v60` | yes | WNS (ns), TNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ss_n40C_1v60_ccsnoise` | yes | WNS (ns), TNS (ns), Fmax (MHz), Utilization, Power (mW) |
| `ss_n40C_1v76` | yes | WNS (ns), TNS (ns), Fmax (MHz), Setup viol., Utilization, Power (mW) |

Predecessor corners closing 100 MHz: 9 of 18; this record: 10 of 18.

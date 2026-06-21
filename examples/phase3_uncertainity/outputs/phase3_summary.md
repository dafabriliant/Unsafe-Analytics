# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **1,000**
- Structures exposed to flooding (Mean EAL > 0): **355** (35.5%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) |
|---|---:|---:|---:|---:|
| HAZUS | 8.3814 | 8.3802 | 8.1283 | 8.6237 |
| NACCS | 7.6277 | 7.6249 | 7.3987 | 7.8556 |

• **Mean Model Difference (NACCS - Hazus): -0.7537 $M (-9.0%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---:|---:|
| 1SNB | 954 | 344 | 7.3365 | 8.1707 | -0.8342 | -10.2% |
| 1SWB | 46 | 11 | 0.2912 | 0.2107 | +0.0804 | +38.2% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 1271380010027_1 | 1SNB | $2,066,513 | $151,527 | $165,050 | $-13,523 |
| 1259460010008_1 | 1SNB | $2,002,250 | $147,090 | $159,550 | $-12,460 |
| 0410080020012_1 | 1SNB | $2,216,335 | $142,007 | $153,420 | $-11,413 |
| 1271380010026_1 | 1SNB | $2,162,508 | $121,715 | $133,356 | $-11,641 |
| 0460500000583_1 | 1SNB | $3,393,909 | $117,565 | $152,255 | $-34,690 |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 22 | 2.2% |
| ANY flag | 22 | 2.2% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

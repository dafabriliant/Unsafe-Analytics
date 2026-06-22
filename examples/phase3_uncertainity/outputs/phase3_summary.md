# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **1,014,675**
- Structures exposed to flooding (Mean EAL > 0): **366,258** (36.1%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |
|---|---:|---:|---:|---:|---:|
| HAZUS | 7365.9136 | 7365.8497 | 7359.6924 | 7372.2221 | $7,259.38 |
| NACCS | 6437.1647 | 6436.9982 | 6431.6712 | 6442.6840 | $6,344.07 |

• **Mean Model Difference (NACCS - Hazus): -928.7489 $M (-12.6%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---|---|---:|---:|
| 1SNB | 963,463 | 347,759 | 6052.5373 | 7086.3268 | $6,282 (1.687%) | $7,355 (1.975%) | -1033.7894 | -14.6% |
| 1SWB | 51,047 | 18,435 | 382.0145 | 276.7713 | $7,484 (2.006%) | $5,422 (1.454%) | +105.2431 | +38.0% |
| 2SNB | 159 | 62 | 2.5754 | 2.7812 | $16,197 (1.369%) | $17,492 (1.479%) | -0.2058 | -7.4% |
| 2SWB | 6 | 2 | 0.0375 | 0.0343 | $6,254 (0.945%) | $5,716 (0.864%) | +0.0032 | +9.4% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 0601510000007_1 | 1SNB | $20,536,840 | $1,018,052 (4.957%) | $1,230,386 (5.991%) | $-212,334 |
| 0601630940010_1 | 1SNB | $16,359,238 | $927,056 (5.667%) | $1,011,530 (6.183%) | $-84,474 |
| 0601510000016_1 | 1SNB | $11,863,207 | $855,722 (7.213%) | $871,038 (7.342%) | $-15,315 |
| 0601610800003_1 | 1SNB | $10,671,691 | $780,121 (7.310%) | $849,116 (7.957%) | $-68,995 |
| 0601620940001_1 | 1SNB | $10,061,189 | $734,258 (7.298%) | $739,391 (7.349%) | $-5,133 |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 20,869 | 2.1% |
| ANY flag | 20,869 | 2.1% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

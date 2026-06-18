# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **1,030,792**
- Structures exposed to flooding (Mean EAL > 0): **48,177** (4.7%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) |
|---|---:|---:|---:|---:|
| HAZUS | 198.6618 | 198.6557 | 198.0270 | 199.3418 |
| NACCS | 115.8698 | 115.8596 | 115.4493 | 116.2934 |

• **Mean Model Difference (NACCS - Hazus): -82.7920 $M (-41.7%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---:|---:|
| 1SNB | 978,840 | 45,712 | 104.1193 | 187.9843 | -83.8650 | -44.6% |
| 1SWB | 51,844 | 2,459 | 11.7203 | 10.6163 | +1.1040 | +10.4% |
| 2SNB | 98 | 4 | 0.0187 | 0.0482 | -0.0294 | -61.1% |
| 2SWB | 10 | 2 | 0.0115 | 0.0130 | -0.0015 | -11.8% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 1143610000006_1 | 1SNB | $3,992,266 | $153,812 | $163,892 | $-10,080 |
| 1030130000002_1 | 1SNB | $7,179,949 | $151,341 | $184,964 | $-33,623 |
| 1030130000001_1 | 1SNB | $7,752,232 | $126,960 | $169,075 | $-42,115 |
| 0952470000005_1 | 1SNB | $3,178,010 | $122,295 | $132,905 | $-10,610 |
| 1043190000003_1 | 1SWB | $1,534,852 | $105,388 | $76,421 | $+28,967 |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 26,576 | 2.6% |
| ANY flag | 26,576 | 2.6% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

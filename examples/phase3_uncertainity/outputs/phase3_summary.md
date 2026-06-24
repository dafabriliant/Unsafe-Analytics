# Phase 3 — Comparative Uncertainty Flood Damage Summary

This report compiles and compares Risk Expected Annual Loss (EAL) simulations under uncertainty for single-family residential structures using two alternative building inventories: **NSI** and **HCAD**.

## Executive Summary Comparisons
• **NSI Total Mean EAL (NACCS):** $0.144M
• **HCAD Total Mean EAL (NACCS):** $0.000M

---
## SECTION 1: NSI Building Inventory Results

# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **759**
- Structures exposed to flooding (Mean EAL > 0): **80** (10.5%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |
|---|---:|---:|---:|---:|---:|
| HAZUS | 0.2570 | 0.2567 | 0.2253 | 0.2903 | $338.66 |
| NACCS | 0.1437 | 0.1430 | 0.1200 | 0.1696 | $189.34 |

• **Mean Model Difference (NACCS - Hazus): -0.1133 $M (-44.1%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---|---|---:|---:|
| 1SNB | 406 | 51 | 0.1057 | 0.1824 | $260 (0.080%) | $449 (0.138%) | -0.0766 | -42.0% |
| 2SNB | 319 | 25 | 0.0230 | 0.0568 | $72 (0.022%) | $178 (0.053%) | -0.0338 | -59.5% |
| 2SWB | 20 | 3 | 0.0114 | 0.0145 | $570 (0.215%) | $727 (0.275%) | -0.0031 | -21.6% |
| 1SWB | 14 | 1 | 0.0036 | 0.0033 | $258 (0.045%) | $238 (0.042%) | +0.0003 | +8.4% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 488996356 | 1SNB | $1,437,018 | $56,891 (3.959%) | $63,954 (4.450%) | $-7,064 |
| 488648806 | 1SNB | $1,402,949 | $7,106 (0.507%) | $14,632 (1.043%) | $-7,526 |
| 489312146 | 2SWB | $913,277 | $6,577 (0.720%) | $8,649 (0.947%) | $-2,071 |
| 485270513 | 1SWB | $300,136 | $3,608 (1.202%) | $3,329 (1.109%) | $+279 |
| 485270537 | 2SWB | $348,335 | $3,023 (0.868%) | $3,691 (1.059%) | $-667 |

## Top 10 Census Tracts Ranked by Total Expected Annual Loss (EAL)

| Rank | Tract Name | GEOID | structures | flooded | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) | Diff % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Census Tract 4226.01 | 48201422601 | 1 | 1 | $56,891 | $63,954 | $-7,064 | -11.0% |
| 2 | Census Tract 4540 | 48201454000 | 74 | 55 | $46,330 | $100,234 | $-53,904 | -53.8% |
| 3 | Census Tract 4222 | 48201422200 | 37 | 14 | $22,366 | $48,059 | $-25,694 | -53.5% |
| 4 | Census Tract 4535.02 | 48201453502 | 6 | 6 | $8,212 | $21,887 | $-13,675 | -62.5% |
| 5 | Census Tract 4224.04 | 48201422404 | 1 | 1 | $7,106 | $14,632 | $-7,526 | -51.4% |
| 6 | Census Tract 4232.04 | 48201423204 | 2 | 1 | $2,103 | $6,090 | $-3,987 | -65.5% |
| 7 | Census Tract 4517 | 48201451700 | 1 | 1 | $520 | $1,826 | $-1,306 | -71.5% |
| 8 | Census Tract 4229 | 48201422900 | 1 | 1 | $182 | $357 | $-175 | -49.1% |
| 9 | Census Tract 4534.03 | 48201453403 | 1 | 0 | $0 | $0 | $+0 | +0.0% |
| 10 | Census Tract 4525.02 | 48201452502 | 43 | 0 | $0 | $0 | $+0 | +0.0% |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 0 | 0.0% |
| ANY flag | 0 | 0.0% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.


---
## SECTION 2: HCAD Building Inventory Results

# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **1,000**
- Structures exposed to flooding (Mean EAL > 0): **0** (0.0%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |
|---|---:|---:|---:|---:|---:|
| HAZUS | 0.0000 | 0.0000 | 0.0000 | 0.0000 | $0.00 |
| NACCS | 0.0000 | 0.0000 | 0.0000 | 0.0000 | $0.00 |

• **Mean Model Difference (NACCS - Hazus): +0.0000 $M (+0.0%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---|---|---:|---:|
| 1SNB | 954 | 0 | 0.0000 | 0.0000 | $0 (0.000%) | $0 (0.000%) | +0.0000 | +0.0% |
| 1SWB | 46 | 0 | 0.0000 | 0.0000 | $0 (0.000%) | $0 (0.000%) | +0.0000 | +0.0% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 1181910010048_1 | 1SNB | $352,809 | $0 (0.000%) | $0 (0.000%) | $+0 |
| 1181910010049_1 | 1SWB | $383,677 | $0 (0.000%) | $0 (0.000%) | $+0 |
| 1181910010039_1 | 1SNB | $446,555 | $0 (0.000%) | $0 (0.000%) | $+0 |
| 1181910010043_1 | 1SNB | $370,983 | $0 (0.000%) | $0 (0.000%) | $+0 |
| 1181910010040_1 | 1SNB | $359,828 | $0 (0.000%) | $0 (0.000%) | $+0 |

## Top 10 Census Tracts Ranked by Total Expected Annual Loss (EAL)

| Rank | Tract Name | GEOID | structures | flooded | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) | Diff % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Census Tract 6726.04 | 48157672604 | 1 | 0 | $0 | $0 | $+0 | +0.0% |
| 2 | Census Tract 4542 | 48201454200 | 362 | 0 | $0 | $0 | $+0 | +0.0% |
| 3 | Census Tract 4543.02 | 48201454302 | 422 | 0 | $0 | $0 | $+0 | +0.0% |
| 4 | Census Tract 4543.03 | 48201454303 | 1 | 0 | $0 | $0 | $+0 | +0.0% |
| 5 | Census Tract 4543.04 | 48201454304 | 79 | 0 | $0 | $0 | $+0 | +0.0% |
| 6 | Census Tract 4543.05 | 48201454305 | 133 | 0 | $0 | $0 | $+0 | +0.0% |
| 7 | nan | nan | 2 | 0 | $0 | $0 | $+0 | +0.0% |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 8 | 0.8% |
| ANY flag | 8 | 0.8% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

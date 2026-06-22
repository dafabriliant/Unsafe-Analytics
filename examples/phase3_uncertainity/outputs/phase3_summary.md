# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **125,303**
- Structures exposed to flooding (Mean EAL > 0): **43,409** (34.6%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |
|---|---:|---:|---:|---:|---:|
| HAZUS | 140.0876 | 140.0886 | 139.6313 | 140.5571 | $1,117.99 |
| NACCS | 81.0326 | 81.0354 | 80.7215 | 81.3435 | $646.69 |

• **Mean Model Difference (NACCS - Hazus): -59.0550 $M (-42.2%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---|---|---:|---:|
| 1SNB | 118,962 | 41,260 | 72.6098 | 132.4629 | $610 (0.204%) | $1,113 (0.372%) | -59.8531 | -45.2% |
| 1SWB | 6,329 | 2,142 | 8.4114 | 7.6006 | $1,329 (0.434%) | $1,201 (0.392%) | +0.8107 | +10.7% |
| 2SNB | 12 | 7 | 0.0115 | 0.0241 | $954 (0.155%) | $2,010 (0.326%) | -0.0127 | -52.5% |

## Top 5 Most-Exposed Structures by EAL

| bldg_id | ddf | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|
| 1175230000003_1 | 1SNB | $2,134,037 | $92,953 (4.356%) | $101,476 (4.755%) | $-8,523 |
| 1169940010005_1 | 1SNB | $1,668,840 | $66,647 (3.994%) | $71,570 (4.289%) | $-4,923 |
| 0551640000009_1 | 1SWB | $2,226,357 | $59,847 (2.688%) | $45,981 (2.065%) | $+13,866 |
| 0551540000014_1 | 1SWB | $1,611,578 | $54,858 (3.404%) | $42,363 (2.629%) | $+12,495 |
| 1302960010030_1 | 1SWB | $877,086 | $51,735 (5.899%) | $33,879 (3.863%) | $+17,856 |

## Top 10 Census Tracts Ranked by Total Expected Annual Loss (EAL)

| Rank | Tract Name | GEOID | structures | flooded | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) | Diff % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Census Tract 4208 | 48201420800 | 892 | 892 | $5,377,628 | $7,208,695 | $-1,831,067 | -25.4% |
| 2 | Census Tract 4209 | 48201420900 | 1,779 | 1,746 | $4,271,805 | $6,782,031 | $-2,510,226 | -37.0% |
| 3 | Census Tract 4226.01 | 48201422601 | 658 | 658 | $4,248,376 | $4,901,016 | $-652,640 | -13.3% |
| 4 | Census Tract 4529 | 48201452900 | 1,035 | 1,035 | $4,230,279 | $5,425,046 | $-1,194,767 | -22.0% |
| 5 | Census Tract 4207 | 48201420700 | 1,043 | 993 | $3,975,677 | $5,411,053 | $-1,435,376 | -26.5% |
| 6 | Census Tract 4219 | 48201421900 | 845 | 806 | $2,626,116 | $3,540,052 | $-913,936 | -25.8% |
| 7 | Census Tract 4123 | 48201412300 | 2,095 | 1,928 | $2,601,109 | $5,565,522 | $-2,964,413 | -53.3% |
| 8 | Census Tract 4536.03 | 48201453603 | 600 | 598 | $2,524,636 | $3,496,526 | $-971,890 | -27.8% |
| 9 | Census Tract 4229 | 48201422900 | 647 | 533 | $2,213,417 | $2,890,831 | $-677,414 | -23.4% |
| 10 | Census Tract 4131 | 48201413100 | 921 | 921 | $2,147,161 | $3,094,892 | $-947,731 | -30.6% |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 2,663 | 2.1% |
| ANY flag | 2,663 | 2.1% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

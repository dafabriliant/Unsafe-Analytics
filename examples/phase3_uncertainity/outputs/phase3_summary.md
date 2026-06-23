# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)

- Structures analysed: **131,347**
- Structures exposed to flooding (Mean EAL > 0): **19,748** (15.0%)

## Total Expected Annual Loss (EAL) Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |
|---|---:|---:|---:|---:|---:|
| HAZUS | 238.4571 | 238.4564 | 237.5381 | 239.3523 | $1,815.47 |
| NACCS | 196.6594 | 196.6461 | 195.8700 | 197.4372 | $1,497.25 |

• **Mean Model Difference (NACCS - Hazus): -41.7976 $M (-17.5%)**

## Expected Annual Loss (EAL) by Archetype

| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |
|---|---:|---:|---:|---:|---|---|---:|---:|
| 1SNB | 124,713 | 18,731 | 185.1200 | 229.5381 | $1,484 (0.409%) | $1,841 (0.508%) | -44.4181 | -19.4% |
| 1SWB | 6,621 | 1,016 | 11.5248 | 8.9047 | $1,741 (0.477%) | $1,345 (0.369%) | +2.6200 | +29.4% |
| 2SWB | 2 | 1 | 0.0147 | 0.0143 | $7,349 (1.754%) | $7,142 (1.704%) | +0.0004 | +2.9% |
| 2SNB | 11 | 0 | 0.0000 | 0.0000 | $0 (0.000%) | $0 (0.000%) | +0.0000 | +0.0% |

## Top 5 Most-Exposed Structures by Inundation Depth

| bldg_id | ddf | 100-yr depth (ft) | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|---:|
| 0861120000042_1 | 1SNB | 17.4 | $355,810 | $25,936 | $28,136 | $-2,201 |
| 0861120000023_1 | 1SNB | 14.5 | $307,305 | $22,552 | $24,602 | $-2,050 |
| 0861120000041_1 | 1SNB | 9.0 | $438,947 | $32,494 | $35,359 | $-2,865 |
| 0871440000002_1 | 1SWB | 8.7 | $379,416 | $35,367 | $29,493 | $+5,874 |
| 0871440000003_1 | 1SNB | 8.2 | $244,361 | $17,755 | $19,361 | $-1,606 |

## Top 5 Most-Exposed Structures by Expected Annual Loss (EAL)

| bldg_id | ddf | 100-yr depth (ft) | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |
|---|---|---:|---:|---:|---:|---:|
| 1030130000002_1 | 1SNB | 2.2 | $7,179,949 | $395,750 | $441,056 | $-45,306 |
| 1030130000001_1 | 1SNB | 2.0 | $7,752,232 | $342,689 | $441,793 | $-99,104 |
| 1143610000006_1 | 1SNB | 3.3 | $3,992,266 | $261,390 | $277,274 | $-15,884 |
| 0936150000005_1 | 1SNB | 0.6 | $8,870,066 | $203,338 | $238,557 | $-35,218 |
| 0952470000005_1 | 1SNB | 2.7 | $3,178,010 | $200,081 | $214,615 | $-14,534 |

## Top 10 Census Tracts Ranked by Total Expected Annual Loss (EAL)

| Rank | Tract Name | GEOID | structures | flooded | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) | Diff % |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 1 | Census Tract 4128 | 48201412800 | 1,559 | 1,391 | $21,998,161 | $26,419,571 | $-4,421,410 | -16.7% |
| 2 | Census Tract 4209 | 48201420900 | 2,024 | 1,765 | $14,973,095 | $18,761,239 | $-3,788,144 | -20.2% |
| 3 | Census Tract 4207 | 48201420700 | 1,142 | 842 | $12,786,446 | $14,139,405 | $-1,352,959 | -9.6% |
| 4 | Census Tract 4208 | 48201420800 | 921 | 896 | $12,209,133 | $14,455,669 | $-2,246,535 | -15.5% |
| 5 | Census Tract 4529 | 48201452900 | 1,099 | 1,086 | $12,204,700 | $14,711,311 | $-2,506,610 | -17.0% |
| 6 | Census Tract 4226.01 | 48201422601 | 656 | 628 | $11,911,991 | $13,058,897 | $-1,146,906 | -8.8% |
| 7 | Census Tract 4131 | 48201413100 | 1,044 | 800 | $10,435,281 | $11,747,567 | $-1,312,286 | -11.2% |
| 8 | Census Tract 4130 | 48201413000 | 950 | 704 | $9,219,044 | $10,971,794 | $-1,752,749 | -16.0% |
| 9 | Census Tract 4219 | 48201421900 | 1,142 | 827 | $7,541,423 | $9,320,689 | $-1,779,266 | -19.1% |
| 10 | Census Tract 4217 | 48201421700 | 1,273 | 530 | $6,477,508 | $8,063,531 | $-1,586,023 | -19.7% |

## HGAC Inventory Data Health Check Summary

| check | flagged | % |
|---|---:|---:|
| Missing/suspicious building stories | 0 | 0.0% |
| Unrecognized land-use classification | 0 | 0.0% |
| Null/low structure value | 2,229 | 1.7% |
| ANY flag | 2,229 | 1.7% |

> Phase 3 runs 1,000 Monte Carlo simulation SOWs. The results compare Expected Annual Loss (EAL) under parametric uncertainty for the first-floor elevation (FFE) and structure value parameters.

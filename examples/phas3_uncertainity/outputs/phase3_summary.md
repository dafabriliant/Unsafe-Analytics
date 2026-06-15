# Phase 3 Uncertainty Propagation Summary Report

## Data Health Check Summary
| check | n_flagged | pct |
| --- | --- | --- |
| Missing/suspicious building stories | 10 | 0.4000 |
| Unrecognized land-use classification | 15 | 0.6000 |
| Null/low structure value | 20 | 0.8000 |
| ANY flag | 45 | 1.8000 |

## EAL Comparative Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) |
| --- | --- | --- | --- | --- |
| HAZUS | 0.2667 | 0.2663 | 0.2503 | 0.2829 |
| NACCS | 0.1547 | 0.1548 | 0.1442 | 0.1651 |

## Key Findings
- Evaluated **2,500** active structures under uncertainty.
- Injected parametric uncertainty across **1000** States of the World (SOWs) using Monte Carlo simulation.
- Modeled First Floor Elevation (FFE) using a Triangular distribution conditioned on foundation type.
- Modeled Replacement Structure Value using a Normal distribution with a Coefficient of Variation (CV) of 0.2.
- Calculated EAL values using a trapezoidal rule integration over return periods: 10, 50, 100, 500-year events.
- Saved full ensemble outputs to `ensemble.pqt` and spatial structures base data to `base_df.pqt`.

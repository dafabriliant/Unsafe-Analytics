# Phase 3 Uncertainty Propagation Summary Report

## Data Health Check Summary
| check | n_flagged | pct |
| --- | --- | --- |
| Missing/suspicious building stories | 0 | 0.0000 |
| Unrecognized land-use classification | 10 | 100.0000 |
| Null/low structure value | 10 | 100.0000 |
| ANY flag | 10 | 100.0000 |

## EAL Comparative Statistics ($ Millions)
| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) |
| --- | --- | --- | --- | --- |
| HAZUS | 0.0000 | 0.0000 | 0.0000 | 0.0000 |
| NACCS | 0.0000 | 0.0000 | 0.0000 | 0.0000 |

## Key Findings
- Evaluated **10** active structures under uncertainty.
- Injected parametric uncertainty across **1000** States of the World (SOWs) using Monte Carlo simulation.
- Modeled First Floor Elevation (FFE) using a Triangular distribution conditioned on foundation type.
- Modeled Replacement Structure Value using a Normal distribution with a Coefficient of Variation (CV) of 0.2.
- Calculated EAL values using a trapezoidal rule integration over return periods: 10, 50, 100, 500-year events.
- Saved full ensemble outputs to `ensemble.pqt` and spatial structures base data to `base_df.pqt`.

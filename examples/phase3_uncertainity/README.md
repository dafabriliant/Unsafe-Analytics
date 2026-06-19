# Phase 3 — UNSAFE with Uncertainty Propagation (Houston, TX Case Study)

Swapping deterministic point estimates for a fully probabilistic Monte Carlo uncertainty framework. Phase 3 incorporates local **Houston-Galveston Area Council (HGAC)** building inventories, samples multi-return period flood depths, and propagates parametric uncertainties in building characteristics and vulnerability curves across **1,000 States of the World (SOWs)**. It also computes Expected Annual Loss (EAL) using trapezoidal integration and compares results between HAZUS and NACCS depth-damage functions.

---

## Technical Concept & Objectives

Traditional flood risk models rely on deterministic inputs, yielding a single "best guess" loss estimate. However, key structural properties (like First Floor Elevation and asset values) and vulnerability relationships (depth-damage curves) have significant uncertainty. 

Phase 3 implements **probabilistic risk assessment** to:
1. **Model Parametric Uncertainty**: Quantify the impact of uncertain building parameters (First Floor Elevation and replacement values) using statistical distributions.
2. **Model Model/Vulnerability Uncertainty**: Evaluate flood losses using both **HAZUS** (with uniform uncertainty) and **NACCS** (with triangular uncertainty) curve libraries.
3. **Calculate Expected Annual Loss (EAL)**: Perform numerical integration of loss over exceedance probabilities (using the trapezoidal rule) for each simulated SOW.
4. **Compare Risk Signatures**: Analyze EAL statistics (Mean, Median, 5th, and 95th percentiles) between the two curve libraries to understand model sensitivity.

---

## Layout of Phase 3 Directory

```
examples/phas3_uncertainity/
├── config.yaml          # Central configuration (CRS, SOWs, FFE dict, return periods)
├── data/
│   ├── interim/
│   │   └── vuln/        # Preprocessed tidy depth-damage curves (Parquet & JSON)
│   └── results/
│       ├── base_df.pqt  # UTM reprojected baseline structures
│       └── ensemble.pqt # 1,000 SOW realizations per structure with losses and EALs
├── notebooks/
│   └── phase3_uncertainty_example.ipynb  # Interactive walkthrough notebook
├── outputs/
│   └── phase3_summary.md  # Comparative EAL stats and data health summary report
└── src/
    ├── config.py        # Resolves paths, loads config.yaml, sets QA thresholds
    ├── ingest.py        # Loads HGAC GPKG, converts polygons to centroids, filters out vacant
    ├── health_check.py  # Flags suspect building records (stories, values, land-use)
    ├── hazard.py        # Samples multi-RP Harvey depth grids at building centroids
    ├── damage.py        # Core Monte Carlo simulator & EAL integration engine
    └── run_phase3.py    # Orchestrates the end-to-end Phase 3 pipeline
```

---

## Detailed Step-by-Step Pipeline Walkthrough

### Step 1: Preprocessing Vulnerability Curves
Before simulations begin, raw vulnerability CSVs are compiled into tidy Parquet databases and JSON max-depth lookup tables under `data/interim/vuln/physical/`.
*   **NACCS Curves**: Tidy data is interpolated to 0.1-foot increments. The parameters represent triangular distributions (Min, Most Likely, Max).
*   **HAZUS Curves**: Formulated with uniform uncertainty of 30% of the point estimate (configured via `unif_unc` parameter). Bounds are saved as lists of `[low, high]`.
*   **Max Depth Dictionaries**: Map each DDF curve to its value at its maximum depth. If a sampled flood depth exceeds the support of the DDF, the function clips it to the maximum depth value rather than throwing an out-of-bounds error.

### Step 2: HGAC Inventory Ingestion (`ingest.py`)
Loads the spatial building inventory from the Phase 2 dataset (`hgac_harris_county.gpkg`):
1.  **Centroid Extraction**: Footprint polygons are converted to point centroids to allow exact overlay with the hazard raster.
2.  **Attribute Standardization**: Coerces stories, structure values (`structure_val`), and foundation types (`foundation`).
3.  **Active Filter**: Excludes vacant parcels (`land_use == 'VAC'`) to focus calculations on exposure.

### Step 3: Data Health Check (`health_check.py`)
Identifies database weak spots using configurable thresholds:
*   **Stories**: Flags buildings with `< 1` or `> 40` stories.
*   **Land Use**: Flags unrecognized land-use classifications (outside `SFR, MFR, COM, HRR, IND`).
*   **Structure Value**: Flags null, zero, critical values ($\le \$1,000$), or suspicious values ($< \$20,000$).
*   Returns an annotated GeoDataFrame with flag indicators and summaries.

### Step 4: Hazard Depth Sampling (`hazard.py`)
Overlaying point centroids onto the Harvey multi-RP depth raster `harvey_grid_harris.tif`.
1.  **Projecting Coordinates**: Reprojects point geometries to match the hazard raster's CRS.
2.  **GDAL Cache Optimization**: Sorts the coordinate list spatially before sampling. This allows points close in space to hit the GDAL block cache, boosting sampling performance and avoiding disk-read bottlenecks.
3.  **Multi-RP Extraction**: Samples depths for 10-year, 50-year, 100-year, and 500-year events.
4.  **Exposure Filtering**: Excludes unexposed buildings (where depth is 0 across all return periods) to keep calculations focused.

### Step 5: Monte Carlo Simulation Engine (`damage.py`)
Generates $N$ SOW realizations (default $1,000$) for each exposed building by drawing parameters from probability distributions:

#### 1. First Floor Elevation (FFE) Uncertainty
First Floor Elevations are simulated using a **Triangular Distribution** parameterized based on the foundation type:
$$FFE \sim \text{Triangular}(\text{Min}, \text{Mode}, \text{Max})$$
The defaults configured in `config.yaml` are:
*   **Slab-on-Grade (S)**: $\text{Triangular}(0.0, 0.5, 1.5)$ feet.
*   **Crawlspace (C)**: $\text{Triangular}(0.0, 1.5, 4.0)$ feet.
*   **Elevated / Basement / Other (B)**: $\text{Triangular}(0.0, 1.5, 4.0)$ feet.

#### 2. Replacement Structure Value ($V_s$) Uncertainty
The structure value is simulated using a **Normal Distribution** centered around the baseline valuation, with a coefficient of variation (CV) of $0.2$:
$$V_s \sim \text{Normal}(\mu = V_{\text{base}}, \sigma = V_{\text{base}} \times \text{CV})$$
Values are bounded below at $\$1.0$ to prevent unphysical negative values.

#### 3. Loss Modeling Ensemble
For each SOW, simulated depths relative to the FFE are calculated. If the building has a basement (`WB` type), the depth calculation is adjusted for basement depth (9 feet for NACCS, 4 feet for HAZUS).
The engine then matches structure occupancy classes (`occtype`) and archetypes to the corresponding DDF and estimates the relative damage fraction:
*   **HAZUS DDFs**: Damage fraction drawn from $\text{Uniform}(\text{Low}, \text{High})$ based on the 30% uniform boundary.
*   **NACCS DDFs**: Damage fraction drawn from $\text{Triangular}(\text{Min}, \text{ML}, \text{Max})$.
*   The relative damage fraction is multiplied by the simulated structure value $V_s$ to yield dollar losses for each return period.

### Step 6: Expected Annual Loss (EAL) Integration (`damage.py`)
Computes the integrated risk for each structure and SOW across the modeled probability spectrum. Using the **Trapezoidal Rule**, the EAL is calculated as:

$$EAL = \sum_{i=1}^{n-1} \frac{L(T_i) + L(T_{i+1})}{2} \times \left( P(T_i) - P(T_{i+1}) \right) + L(T_n) \times P(T_n)$$

Where:
*   $T = [10, 50, 100, 500]$ represent return periods in years.
*   $P(T) = [0.1, 0.02, 0.01, 0.002]$ represent exceedance probabilities ($1 / T$).
*   $L(T)$ is the simulated loss in dollars under a given return period.
*   The final term $L(T_n) \times P(T_n)$ (i.e., $L(500) \times 0.002$) represents the tail trapezoid, assuming damage remains constant at the 500-yr level for lower probabilities.

### Step 7: Outputs and Deliverables (`run_phase3.py`)
Saves results and generates summary reports:
*   **`data/results/base_df.pqt`**: Baseline spatial inventory reprojected to Harris County UTM Zone 15N (`EPSG:32615`).
*   **`data/results/ensemble.pqt`**: Main simulation database with 1,000 SOW realizations of each building's simulated characteristics, losses, and EAL estimates.
*   **`outputs/phase3_summary.md`**: Text summary showing:
    *   Data Health Check results.
    *   Comparative EAL stats ($M) for HAZUS vs. NACCS (Mean, Median, 5th, and 95th percentiles).

---

## Comparative Metrics Summary

Running the pipeline on the mock dataset yields the following EAL statistics ($ Millions):

| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) |
| :--- | :--- | :--- | :--- | :--- |
| **HAZUS** | $0.2658 | $0.2658 | $0.2495 | $0.2820 |
| **NACCS** | $0.1543 | $0.1544 | $0.1435 | $0.1652 |

### Key Observations:
*   **HAZUS EAL** is significantly higher (~72% higher mean EAL) compared to **NACCS EAL** for the same set of structures and depths. This highlights the high sensitivity of risk estimates to the choice of depth-damage curves, emphasizing the value of comparing multiple curve libraries.
*   The percentiles reflect the propagated uncertainty band: for NACCS, the 90% confidence interval of EAL spans from $0.1435M to $0.1652M, while for HAZUS it spans from $0.2495M to $0.2820M.

---

## How to Run Phase 3

### Command Line
Run the end-to-end pipeline from the package root:
```bash
conda activate unsafe_env
python examples/phas3_uncertainity/src/run_phase3.py
```

### Interactive Notebook
For a step-by-step interactive inspection of distributions and outputs, run:
```bash
jupyter notebook examples/phas3_uncertainity/notebooks/phase3_uncertainty_example.ipynb
```

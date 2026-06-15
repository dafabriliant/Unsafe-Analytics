# Phase 2 — HGAC Local Inventory Flood Damage Pipeline (Houston, TX)

Swapping the National Structure Inventory (NSI) for the local **Houston-Galveston Area Council (HGAC)** building footprint inventory, keeping the deterministic depth-damage curves.

The work in this phase focuses on standardizing the local shapefile/geopackage attributes, converting footprint polygons into point centroids on the fly, and matching HGAC land-use classifications to standard USACE/NACCS curves.

---

## Setup — environment
This example runs inside the same dedicated conda environment (`unsafe-houston`) as Phase 1:
```bash
conda activate unsafe-houston
```

---

## Layout
```
phase2_local_deterministic/
├── environment.yml      # conda env (reused from Phase 1)
├── requirements.txt     # pip alternative
├── src/
│   ├── config.py        # paths, CRS, mapping categories, QA thresholds
│   ├── ingest.py        # [1] loads HGAC, converts footprints to centroids, drops VAC
│   ├── health_check.py  # [Data Health Check] flags invalid stories/values/landuse
│   ├── mapping.py       # [2] matches HGAC land-use + stories + foundation to curves
│   ├── ddf.py           # curve library loader & linear interpolator
│   ├── hazard.py        # [3a] samples Harvey depth grid at structure centroids
│   ├── damage.py        # [3b] vectorized damage engine + dynamic FFE inference
│   ├── report.py        # [4] tabular summary & spatial GPKG output writer
│   ├── report_pdf.py    # [5] premium ReportLab PDF compiler with charts
│   └── run_phase2.py    # orchestrates the whole pipeline flow
├── notebooks/
│   └── phase2_local_deterministic_example.ipynb  # Interactive walkthrough notebook
├── data/
│   ├── hgac_harris_county.gpkg  # Synthetic HGAC local building inventory mock data
│   ├── naccs_ddfs.csv           # Curve values library
│   ├── haz_fl_dept.csv
│   ├── haz_fl_occ.csv
│   └── riverine_ids.csv
└── outputs/             # results land here
```

---

## Run
Run the orchestration script:
```bash
cd examples/phase2_local_deterministic
python src/run_phase2.py
```

To run with custom inputs:
```bash
python src/run_phase2.py --hgac data/your_hgac_file.gpkg --depth path/to/your_raster.tif --depth-units ft
```

---

## HGAC to DDF Mapping Rules
Local inventories classify structures differently than national inventories. The mapping rules in [src/mapping.py](file:///d:/Unsafe%20Project/unsafe-analytic/examples/phase2_local_deterministic/src/mapping.py) translate them dynamically:

1. **Single Family Residential (`SFR`)**: Maps to `RES1` curves.
   - 1 story -> `1SNB` (or `1SWB` if basement)
   - 2+ stories -> `2SNB` (or `2SWB` if basement)
2. **Multi-Family Residential (`MFR`)**: Maps to `RES3A` curves.
   - <=2 stories -> `3A-1SNB` (Apartments, 1 story, no basement)
   - >=3 stories -> `3A-3SNB` (Apartments, 3 stories, no basement)
3. **High-Rise Residential (`HRR`)**: Mapped to `URBH` (Urban high rise).
4. **Commercial (`COM`)**:
   - Stories >= 3 or structure value > $1,000,000 -> `ENG` (Commercial Engineered)
   - Else -> `PRE` (Commercial Pre-engineered)
5. **Industrial (`IND`)**: Fallback to `PRE` (Commercial Pre-engineered).
6. **Elevated / Pile Foundations**: Found type with `PILE` or `PIER` maps to `OPEN` (Open pile) or `ENC` (Enclosed pile).

---

## Dynamic FFE Inference
If the local inventory lacks explicit foundation height / first-floor elevation (`found_ht`) values, the pipeline dynamically infers values based on foundation types:
- **Slab on Grade / Basement**: 1.0 foot
- **Crawlspace**: 2.0 feet
- **Piles / Piers / Elevated**: 6.0 feet

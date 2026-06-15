# Phase 1 — Deterministic Flood Damage Pipeline (Houston, TX)

End-to-end **deterministic** baseline: NSI structures × a flood depth grid ×
depth-damage functions → one damage number per structure (no uncertainty).

## Setup — environment first (Windows + Miniforge)
Run everything inside a dedicated conda env so versions are reproducible.
In the **Miniforge Prompt**, from inside this folder:
```bash
conda env create -f environment.yml      # one-time: builds the env
conda activate unsafe-houston            # activate it every session
python -m pip install -U pip             # optional (use python -m pip, not bare pip)
```
In **VSCode**: Ctrl+Shift+P → "Python: Select Interpreter" → pick `unsafe-houston`.

> Already have the lab's `unsafe-houston` env from `examples/env/environment.yml`?
> You can reuse it — just confirm `geopandas` and `rasterio` are installed
> (`conda list geopandas rasterio`).

## Layout
```
phase1_deterministic/
├── environment.yml      # conda env (use this)
├── requirements.txt     # pip alternative
├── src/
│   ├── config.py        # paths, CRS, UNITS, health-check thresholds
│   ├── ingest.py        # [1] load NSI (GeoJSON/CSV) + residential subset
│   ├── health_check.py  # [Data Health Check] flag NSI weak spots
│   ├── ddf.py           # [2] DDF curves + interpolation + occtype matching
│   ├── hazard.py        # [3a] sample depth raster at each structure (metres)
│   ├── damage.py        # [3b] vectorised deterministic damage engine
│   ├── report.py        # [4] summary report + GeoPackage writer
│   ├── report_pdf.py    # [5] premium ReportLab PDF compiler with charts
│   └── run_phase1.py    # orchestrates the whole flow
├── notebooks/
│   └── phase1_deterministic_example.ipynb  # Interactive walk-through notebook
├── data/                # inputs (synthetic example included)
└── outputs/             # results land here
```

## Run
```bash
cd phase1_deterministic
python src/run_phase1.py                              # uses data/ defaults
python src/run_phase1.py --nsi data/nsi_houston.geojson \
                         --depth data/harvey_depth.tif --depth-units m
```

## Inputs
- **NSI**: GeoJSON (with geometry) or CSV (with lon/lat). Needs columns
  `fd_id, occtype, st_damcat, num_story, found_type, found_ht, val_struct`.
- **Depth grid**: GeoTIFF. Harvey PRIMo grid is in **metres** → keep
  `--depth-units m` (the engine converts to feet exactly once).

> The files in `data/` are **synthetic** placeholders so the pipeline runs
> out-of-the-box. Replace them with real NSI (FIPS 48201) and the Harvey
> depth grid before reporting results.

## Outputs
- `outputs/damage_per_structure.gpkg` — per-structure damage, CRS EPSG:32615
- `outputs/phase1_summary.md` — totals, by-archetype, top-5, health check
- `outputs/nsi_health_flags.csv` — flagged records with reasons
- `outputs/phase1_summary_report.pdf` — premium ReportLab compiled PDF summary report

## Two things to remember
1. **Units**: depths are sampled in metres and converted to feet **once**, in
   `damage.py`. Never pre-convert (double conversion inflates damage ~3.3×).
2. **DDF curves are now official NACCS "Most Likely"** loaded from
   `data/naccs_ddfs.csv`. HAZUS curves are also available in `data/haz_fl_dept.csv`
   with routing via `data/riverine_ids.csv` (for Phase 2 comparison).

## Recent Updates & Fixes
- **Notebook JSON Fix**: Fixed a JSON schema validation error in the interactive walkthrough notebook ([phase1_deterministic_example.ipynb](file:///d:/Unsafe%20Project/unsafe-analytic/examples/phase1_deterministic/notebooks/phase1_deterministic_example.ipynb)). The cell with ID `viz4_code` was missing the mandatory `"outputs": []` key, which caused validation to fail under Jupyter.
- **Notebook Signed & Trusted**: Signed and trusted the notebook via `jupyter trust` so that all interactive Folium maps and inline plots load seamlessly.


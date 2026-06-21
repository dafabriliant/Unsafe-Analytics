# Phase 3 Guidance: Uncertainty Propagation & Data Sources

This document describes the configuration and data filtering rules implemented for **Phase 3 — UNSAFE with Uncertainty Propagation** to match the Phase 1 & Phase 2 settings.

---

## 1. Which Depth Grid File is Being Used?

### The Raster Source
Phase 3 has been updated to use the real flood depth dataset from your database folder:
- **Config Path:** `d:/Kuliahhh/SEMSTER 6/GIS/database/Harvey_Depths_3m_Final.gdb` (resolved in `examples/phase3_uncertainity/src/config.py`).
- **File Format:** ESRI File Geodatabase (FileGDB) directory.
- **Connection Method:** The pipeline uses `rasterio` and the GDAL `OpenFileGDB` driver to read the raster dataset.

### Layer Specifications
- **Layer Name:** `Harvey_Depths_3m_v3`
- **RP Mapping:** Since the geodatabase contains exactly one raster layer (`Harvey_Depths_3m_v3`), `config.yaml` is configured with `haz_filename: "Harvey_Depths_3m_v3"`. This samples the real Hurricane Harvey flood depth grid for all return period slots (`0_2`, `01`, `02`, `10`) to propagate building-level parameter uncertainties under this specific hazard event.

---

## 2. Residential Data Filtering (Single & Multi-Family Only)

### Implemented Filter
Calculations are restricted to **Single-Family Residential (SFR)** and **Multi-Family Residential (MFR)** structures.

#### Function in `examples/phase3_uncertainity/src/ingest.py`
The following function has been added to [ingest.py](file:///d:/Kuliahhh/SEMSTER%206/GIS/Unsafe-Analytics/examples/phase3_uncertainity/src/ingest.py):

```python
def filter_residential_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter to keep only Single Family and Multi-Family residential structures (SFR, MFR)."""
    keep = gdf["land_use"].astype(str).str.upper().isin(["SFR", "MFR"])
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] residential single & multi family filter: "
          f"{n_after}/{n_before} kept, {n_before - n_after} non-residential/other dropped.")
    return gdf.loc[keep].copy()
```

#### Integration in `examples/phase3_uncertainity/src/run_phase3.py`
The function is executed during **Step 2 (Ingestion)** of [run_phase3.py](file:///d:/Kuliahhh/SEMSTER%206/GIS/Unsafe-Analytics/examples/phase3_uncertainity/src/run_phase3.py):

```python
    # Filter out active structures
    gdf = ingest.filter_active_structures(gdf)
    
    # Keep only residential single & multi family structures
    gdf = ingest.filter_residential_structures(gdf)
```

This ensures commercial (`COM`), industrial (`IND`), vacant (`VAC`), and high-rise residential (`HRR`) records are completely excluded from the simulations.

---

## 3. Ingestion Limits: Optimal Settings & Purpose

- **For Testing / Modification (Optimal Limit: `1000`):** Use the default limit to quickly verify code execution and check output layouts.
  ```bash
  python examples/phase3_uncertainity/src/run_phase3.py --limit 1000
  ```
- **For Production / Final Analysis (Optimal Limit: `0` or `None`):** Set `--limit 0` to disable the limit and run the pipeline on the full residential building inventory.
  ```bash
  python examples/phase3_uncertainity/src/run_phase3.py --limit 0
  ```

---

## 4. Phase 3 Data Inputs & Sources

| Data Component | Format / Files | Description | Source |
| :--- | :--- | :--- | :--- |
| **Building Inventory** | `hgac_harris_county.gpkg` | GeoPackage containing polygon building footprints and attributes: `bldg_id`, `land_use`, `stories`, `foundation`, `structure_val`, `found_ht`. | **Houston-Galveston Area Council (HGAC)** GIS building database. |
| **Flood Hazard Grids** | `Harvey_Depths_3m_Final.gdb` | ESRI File Geodatabase containing the real Hurricane Harvey flood depths layer (`Harvey_Depths_3m_v3`). | **Hurricane Harvey PRIMo Hindcast** (single-event reconstruction). |
| **Vulnerability Curves (DDFs)** | `.csv` to `.pqt` and `.json` in `data/interim/vuln/` | Depth-Damage Functions mapping relative water depth to fractional structure loss. <br>1. **HAZUS** (uses Uniform 30% uncertainty bounds).<br>2. **NACCS** (uses Triangular uncertainty bounds). | **Federal Emergency Management Agency (FEMA)** (Hazus) and **U.S. Army Corps of Engineers (USACE)** (North Atlantic Coast Comprehensive Study - NACCS). |

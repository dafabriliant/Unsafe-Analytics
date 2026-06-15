"""
ingest.py
=========
Read a subset of National Structure Inventory (NSI) data for a Houston
neighbourhood and return a clean GeoDataFrame.

Accepts either:
  * GeoJSON  (already has geometry), or
  * CSV      (must contain longitude/latitude columns -> Point geometry)

The NSI fields Phase 1 relies on:
    fd_id        unique structure id
    occtype      occupancy type, e.g. "RES1-1SNB"
    st_damcat    damage category, e.g. "RES" / "COM"
    num_story    number of stories
    found_type   foundation code ('B','C','S',...)
    found_ht     foundation height / first-floor elevation (FEET)
    val_struct   structure replacement value (USD)
    geometry     point location

References
----------
- NSI delivers WGS84 (EPSG:4326): Pollack et al. (2025) UNSAFE v0.1 docs, p.2
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import pandas as pd

from config import NSI_CRS, RESIDENTIAL_OCC_PREFIX

# Columns we keep / require downstream.
CORE_COLS = ["fd_id", "occtype", "st_damcat", "num_story",
             "found_type", "found_ht", "val_struct"]

# Common longitude/latitude column spellings found in NSI CSV exports.
_LON_NAMES = ["x", "lon", "longitude", "X", "Longitude"]
_LAT_NAMES = ["y", "lat", "latitude", "Y", "Latitude"]


def _first_present(cols, candidates):
    for c in candidates:
        if c in cols:
            return c
    return None


def load_nsi(path: str | Path, crs_in: str = NSI_CRS, skip_features: int = 0, max_features: int = None) -> gpd.GeoDataFrame:
    """
    Load NSI data from GeoJSON, GPKG, or CSV into a GeoDataFrame (WGS84) with support for chunking.

    Parameters
    ----------
    path : str or Path
        Path to a .geojson/.json/.gpkg (with geometry) or .csv (with lon/lat).
    crs_in : str
        CRS of the input coordinates (NSI is always EPSG:4326).
    skip_features : int
        Number of features to skip from the beginning of the file (0-indexed).
    max_features : int
        Maximum number of features to read.

    Returns
    -------
    geopandas.GeoDataFrame
        Standardised inventory with CORE_COLS (+ geometry), CRS = crs_in.
    """
    path = Path(path)
    suffix = path.suffix.lower()

    if suffix in (".geojson", ".json", ".gpkg"):
        load_cols = None
        try:
            import pyogrio
            info = pyogrio.read_info(path)
            avail_cols = info.get("fields", [])
            load_cols = [c for c in CORE_COLS if c in avail_cols]
            gdf = pyogrio.read_dataframe(path, columns=load_cols, skip_features=skip_features, max_features=max_features)
        except Exception:
            if load_cols is None:
                try:
                    import fiona
                    with fiona.open(path) as src:
                        avail_cols = list(src.schema["properties"].keys())
                    load_cols = [c for c in CORE_COLS if c in avail_cols]
                except Exception:
                    load_cols = None
            gdf = gpd.read_file(path, columns=load_cols, skip_features=skip_features, rows=max_features)
            
        if gdf.crs is None:
            gdf = gdf.set_crs(crs_in)
    elif suffix == ".csv":
        df = pd.read_csv(path)
        if max_features is not None:
            df = df.iloc[skip_features : skip_features + max_features]
        lon = _first_present(df.columns, _LON_NAMES)
        lat = _first_present(df.columns, _LAT_NAMES)
        if lon is None or lat is None:
            raise ValueError(
                "CSV must contain longitude/latitude columns "
                f"(looked for {_LON_NAMES} / {_LAT_NAMES})."
            )
        gdf = gpd.GeoDataFrame(
            df, geometry=gpd.points_from_xy(df[lon], df[lat]), crs=crs_in
        )
    else:
        raise ValueError(f"Unsupported file type: {suffix}. Use .geojson, .gpkg or .csv.")

    return _standardise(gdf)


def _standardise(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Coerce dtypes and ensure all CORE_COLS exist (missing -> NaN)."""
    gdf = gdf.copy()
    for col in CORE_COLS:
        if col not in gdf.columns:
            gdf[col] = pd.NA
    # Identifiers as strings; numeric fields coerced (bad -> NaN, caught by QA).
    gdf["fd_id"] = gdf["fd_id"].astype(str)
    for col in ["num_story", "found_ht", "val_struct"]:
        gdf[col] = pd.to_numeric(gdf[col], errors="coerce")
    for col in ["occtype", "st_damcat", "found_type"]:
        gdf[col] = gdf[col].astype("category")
    return gdf[CORE_COLS + ["geometry"]]


def subset_residential(gdf: gpd.GeoDataFrame,
                       occ_prefix: str = RESIDENTIAL_OCC_PREFIX
                       ) -> gpd.GeoDataFrame:
    """
    Keep only single-family residential structures (occtype starts with RES1).

    Logs how many rows were dropped so the filter is auditable.

    Parameters
    ----------
    gdf : GeoDataFrame
    occ_prefix : str
        occtype prefix to keep (default "RES1").

    Returns
    -------
    GeoDataFrame
        Residential subset (a copy).
    """
    keep = gdf["occtype"].str.startswith(occ_prefix).fillna(False)
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] residential filter ({occ_prefix}*): "
          f"{n_after}/{n_before} kept, {n_before - n_after} dropped.")
    return gdf.loc[keep].copy()

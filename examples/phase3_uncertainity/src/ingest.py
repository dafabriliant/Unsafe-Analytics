"""
ingest.py
=========
Read the HGAC local building inventory data and return a clean GeoDataFrame
with standardized attributes and point geometries (centroids).
"""

from __future__ import annotations

from pathlib import Path
import geopandas as gpd
import pandas as pd
import numpy as np
import time

from config import PATHS, HGAC_CRS, THRESHOLDS

# Standard columns expected by the damage engine
CORE_COLS = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "found_ht"]

def load_hgac(path: str | Path, crs_in: str = HGAC_CRS, limit: int | None = None) -> gpd.GeoDataFrame:
    """
    Load HGAC local inventory data from GeoPackage (reused from Phase 2).
    Ground elevations are defaulted to 0.0 as relative heights of flood are used.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"HGAC source file not found at: {path}")
        
    gdf = gpd.read_file(path)

    # Detect if input is NSI and map its schema to match HGAC/HCAD columns
    if "fd_id" in gdf.columns:
        print("  [ingest] NSI dataset detected. Mapping NSI schema to HCAD schema...")
        gdf = gdf.rename(columns={
            "fd_id": "bldg_id",
            "num_story": "stories",
            "val_struct": "structure_val"
        })
        
        # Map NSI occtype RES1 -> SFR, other RES -> MFR
        if "occtype" in gdf.columns:
            gdf["land_use"] = np.where(gdf["occtype"].astype(str).str.startswith("RES1").fillna(False), "SFR",
                                       np.where(gdf["occtype"].astype(str).str.startswith("RES").fillna(False), "MFR", "UNKNOWN"))
        else:
            gdf["land_use"] = "SFR"
            
        # Map NSI found_type (S -> Slab on Grade, C -> Crawlspace, B -> Basement)
        if "found_type" in gdf.columns:
            fnd_desc_map = {
                "S": "Slab on Grade",
                "C": "Crawlspace",
                "B": "Basement"
            }
            gdf["foundation"] = gdf["found_type"].map(fnd_desc_map).fillna("Slab on Grade")
        else:
            gdf["foundation"] = "Slab on Grade"

    if limit is not None and limit > 0 and len(gdf) > limit:
        print(f"  [Info] Limiting ingestion to first {limit:,} structures.")
        gdf = gdf.head(limit).copy()

    if gdf.crs is None:
        gdf = gdf.set_crs(crs_in)

    gdf_centroid = _standardize_and_polygon_to_centroid(gdf)
    
    # Initialize ground elevation and absolute FFE for downstream compatibility
    gdf_centroid["ground_elev"] = 0.0
    gdf_centroid["ffe_el"] = gdf_centroid["ground_elev"] + gdf_centroid["found_ht"]

    return gdf_centroid

def _standardize_and_polygon_to_centroid(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Coerce columns, handle geometry type, and extract centroids for polygons."""
    g = gdf.copy()

    # Ensure all core columns exist
    for col in CORE_COLS:
        if col not in g.columns:
            g[col] = pd.NA

    # Standardize data types
    g["bldg_id"] = g["bldg_id"].astype(str)
    g["stories"] = pd.to_numeric(g["stories"], errors="coerce").fillna(1).astype(int)
    
    # Gracefully handle null / low structure values. Fill NaN with 0.0 so we can process them.
    g["structure_val"] = pd.to_numeric(g["structure_val"], errors="coerce").fillna(0.0).astype(float)
    g["found_ht"] = pd.to_numeric(g["found_ht"], errors="coerce").fillna(1.0).astype(float)
    
    # Text classifications
    g["land_use"] = g["land_use"].astype("string").fillna("UNKNOWN")
    g["foundation"] = g["foundation"].astype("string").fillna("Slab on Grade")

    # Extract centroids for polygons/multipolygons if geometry is not already Points
    if not g.geometry.geom_type.eq("Point").all():
        print("[ingest] Converting building footprint geometries to centroids...")
        # Project to a projected CRS (EPSG:32615) first before calculating centroids to avoid warning
        g["geometry"] = g.to_crs("EPSG:32615").geometry.centroid.to_crs(g.crs)

    return g

def filter_active_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter out vacant land/parcels or non-structures."""
    keep = gdf["land_use"].astype(str).str.upper() != "VAC"
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] active structures filter: "
          f"{n_after}/{n_before} kept, {n_before - n_after} vacant dropped.")
    return gdf.loc[keep].copy()

def filter_residential_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter to keep only Single Family and Multi-Family residential structures (SFR, MFR)."""
    keep = gdf["land_use"].astype(str).str.upper().isin(["SFR", "MFR"])
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] residential single & multi family filter: "
          f"{n_after}/{n_before} kept, {n_before - n_after} non-residential/other dropped.")
    return gdf.loc[keep].copy()


"""
ingest.py
=========
Read the HGAC local building inventory data and return a clean GeoDataFrame
with standardized attributes and point geometries (centroids).

Supports:
  1. Reading our synthetic GPKG dataset (default fallback).
  2. The real-world `get_hgac_geo` function which joins HCAD parcel shapefiles,
     residential building tables, stories from fixtures, and foundations from
     structural elements, and samples elevation values on-the-fly from the DEM VRT.
"""

from __future__ import annotations

from pathlib import Path
import geopandas as gpd
import pandas as pd
import rasterio
import numpy as np
import pyogrio
import time

from config import HGAC_CRS

# Standard columns expected by the damage engine
CORE_COLS = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "found_ht"]

def load_hgac(path: str | Path, crs_in: str = HGAC_CRS) -> gpd.GeoDataFrame:
    """
    Load HGAC local inventory data from GeoPackage/Shapefile (fallback).
    """
    path = Path(path)
    gdf = gpd.read_file(path, engine="pyogrio")

    if gdf.crs is None:
        gdf = gdf.set_crs(crs_in)

    return _standardize_and_polygon_to_centroid(gdf)

def _standardize_and_polygon_to_centroid(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Coerce columns, handle geometry type, and extract centroids for polygons."""
    g = gdf.copy()

    # Ensure all core columns exist
    for col in CORE_COLS:
        if col not in g.columns:
            g[col] = pd.NA

    # Standardize data types
    g["bldg_id"] = g["bldg_id"].astype(str)
    g["stories"] = pd.to_numeric(g["stories"], errors="coerce")
    g["structure_val"] = pd.to_numeric(g["structure_val"], errors="coerce")
    g["found_ht"] = pd.to_numeric(g["found_ht"], errors="coerce")
    
    # Text classifications
    g["land_use"] = g["land_use"].astype("string").fillna("UNKNOWN")
    g["foundation"] = g["foundation"].astype("string").fillna("Slab on Grade")

    # Extract centroids for polygons/multipolygons
    if not g.geometry.geom_type.eq("Point").all():
        g["geometry"] = g.geometry.centroid

    # Return all columns to preserve extra variables like ground_elev and absolute FFE
    return g

def filter_active_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter out vacant land/parcels or non-structures."""
    keep = gdf["land_use"].str.upper() != "VAC"
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] active structures filter: "
          f"{n_after}/{n_before} kept, {n_before - n_after} vacant dropped.")
    return gdf.loc[keep].copy()

# --------------------------------------------------------------------------
# Real-world HCAD + DEM Integration Function
# --------------------------------------------------------------------------
def get_hgac_geo(parcel_path: str | Path,
                 building_path: str | Path,
                 fixtures_path: str | Path,
                 structural_path: str | Path,
                 vrt_path: str | Path = 'houston_dem.vrt') -> gpd.GeoDataFrame:
    """
    Consolidate HCAD parcel shapefiles, buildings, stories from fixtures,
    and foundations from structural elements, then sample elevations from the VRT.

    Uses optimized attribute-first matching and spatially sorted raster sampling
    to handle 1.28 million structures efficiently.
    """
    print("[ingest] Loading spatial parcels attributes (no geometry) and building tables...")
    
    # 1. Load parcel attributes without geometry first (using columns=['HCAD_NUM'])
    t0 = time.time() if 'time' in globals() else 0
    df_parcels = pyogrio.read_dataframe(parcel_path, read_geometry=False, columns=['HCAD_NUM'], fid_as_index=True)
    df_parcels['HCAD_NUM'] = df_parcels['HCAD_NUM'].astype(str).str.strip()
    df_parcels = df_parcels.reset_index() # columns: ['fid', 'HCAD_NUM']
    
    # 2. Read building records
    df_bldg = pd.read_csv(
        building_path, 
        sep='\t', 
        usecols=['acct', 'property_use_cd', 'bld_num', 'cama_replacement_cost'],
        dtype={'acct': str, 'property_use_cd': str, 'bld_num': float},
        low_memory=False, 
        encoding='latin1'
    )
    df_bldg['acct'] = df_bldg['acct'].astype(str).str.strip()
    df_bldg['bld_num'] = df_bldg['bld_num'].fillna(1).astype(int)
    
    # 3. Extract number of stories from fixtures.txt (filtered for type 'STC')
    print("[ingest] Extracting story heights from fixtures...")
    chunks = []
    for chunk in pd.read_csv(
        fixtures_path, 
        sep='\t', 
        usecols=['acct', 'bld_num', 'type', 'units'], 
        dtype={'acct': str, 'bld_num': float, 'type': str, 'units': float},
        encoding='latin1', 
        chunksize=200000
    ):
        chunk_filtered = chunk[chunk['type'].str.strip() == 'STC']
        chunks.append(chunk_filtered)
    df_stories = pd.concat(chunks) if chunks else pd.DataFrame(columns=['acct', 'bld_num', 'units'])
    df_stories['acct'] = df_stories['acct'].astype(str).str.strip()
    df_stories['bld_num'] = df_stories['bld_num'].fillna(1).astype(int)
    df_stories = df_stories.rename(columns={'units': 'stories'})
    
    # 4. Extract foundation type from structural_elem1.txt (filtered for type 'FND')
    print("[ingest] Extracting foundation codes from structural elements...")
    chunks = []
    for chunk in pd.read_csv(
        structural_path, 
        sep='\t', 
        usecols=['acct', 'bld_num', 'type', 'category_dscr'], 
        dtype={'acct': str, 'bld_num': float, 'type': str, 'category_dscr': str},
        encoding='latin1', 
        chunksize=200000
    ):
        chunk_filtered = chunk[chunk['type'].str.strip() == 'FND']
        chunks.append(chunk_filtered)
    df_found = pd.concat(chunks) if chunks else pd.DataFrame(columns=['acct', 'bld_num', 'category_dscr'])
    df_found['acct'] = df_found['acct'].astype(str).str.strip()
    df_found['bld_num'] = df_found['bld_num'].fillna(1).astype(int)
    df_found = df_found.rename(columns={'category_dscr': 'foundation'})
    
    # 5. Join building attributes with stories and foundations
    print("[ingest] Merging tabular attributes...")
    df_attributes = df_bldg.merge(df_stories, on=['acct', 'bld_num'], how='left')
    df_attributes = df_attributes.merge(df_found, on=['acct', 'bld_num'], how='left')
    
    # 6. Join parcels shapefile attributes with building attributes
    print("[ingest] Joining spatial footprints attributes with tabular properties...")
    df_merged = df_parcels.merge(df_attributes, left_on='HCAD_NUM', right_on='acct', how='inner')
    
    # 7. Read the shapefile with geometry ONLY for the matched FIDs to save RAM and time
    print(f"[ingest] Loading all spatial geometries from Parcels.shp (sequential read, no attributes)...")
    gdf_parcels_geom = pyogrio.read_dataframe(parcel_path, columns=[], fid_as_index=True)
    gdf_parcels_geom = gdf_parcels_geom.reset_index()[['fid', 'geometry']]
    
    # Join geometries back to attributes and convert to GeoDataFrame
    gdf_final = gdf_parcels_geom.merge(df_merged, on='fid', how='inner')
    gdf_final = gpd.GeoDataFrame(gdf_final, geometry='geometry', crs=gdf_parcels_geom.crs)
    print(f"[ingest] Ingestion completed; {len(gdf_final):,} building records matched.")
    
    # 8. Calculate centroids of the parcel footprints in their native CRS first
    print("[ingest] Calculating parcel centroids in native CRS...")
    centroids_native = gdf_final.geometry.centroid
    
    # Filter out invalid or None geometries from both gdf_final and centroids
    valid_mask = centroids_native.notna() & (~centroids_native.is_empty)
    gdf_final = gdf_final.loc[valid_mask].copy()
    centroids_native = centroids_native.loc[valid_mask]
    
    # Reproject ONLY the centroids to the DEM CRS dynamically before sampling
    gpkg_cache = Path("d:/Unsafe Project/unsafe-analytic/examples/phase2_local_deterministic/outputs/damage_per_structure_local.gpkg")
    cached_elevs = None
    if gpkg_cache.exists():
        try:
            print(f"[ingest] Found pre-computed GPKG at {gpkg_cache}. Reusing ground elevations...")
            df_cache = pyogrio.read_dataframe(gpkg_cache, columns=['bldg_id', 'ground_elev'])
            df_cache['bldg_id'] = df_cache['bldg_id'].astype(str).str.strip()
            cached_elevs = dict(zip(df_cache['bldg_id'], df_cache['ground_elev']))
        except Exception as e:
            print(f"[ingest] Warning: Could not read cache: {e}")

    with rasterio.open(vrt_path) as src:
        vrt_crs = src.crs
        print(f"[ingest] Reprojecting centroids to DEM CRS: {vrt_crs}...")
        centroids_geom = gpd.GeoSeries(centroids_native, crs=gdf_final.crs)
        centroids_projected = centroids_geom.to_crs(vrt_crs)
        
        if cached_elevs is not None:
            print("[ingest] Mapping cached ground elevations...")
            hcad_strs = gdf_final['HCAD_NUM'].astype(str).str.strip()
            ground_elevs = hcad_strs.map(cached_elevs).fillna(0.0).values
            gdf_final['ground_elev'] = ground_elevs
            is_cached = True
        else:
            is_cached = False
            # Extract ground elevation from VRT using spatially sorted sampling to prevent cache thrashing
            print("[ingest] Sampling ground elevation from DEM virtual raster index (with spatial sorting)...")
            orig_indices = np.arange(len(gdf_final))
            coords_with_idx = [((geom.x, geom.y), idx) for geom, idx in zip(centroids_projected, orig_indices)]
            
            # Sort coords spatially by X then Y
            coords_sorted_idx = sorted(coords_with_idx, key=lambda item: (int(item[0][0]/10000), int(item[0][1]/10000), item[0][0], item[0][1]))
            
            sorted_coords = [item[0] for item in coords_sorted_idx]
            sorted_indices = [item[1] for item in coords_sorted_idx]
            
            # Sample in sorted order
            sampled_vals = [val[0] for val in src.sample(sorted_coords)]
            
            # Reconstruct original order
            ground_elevs = np.zeros(len(gdf_final))
            ground_elevs[sorted_indices] = sampled_vals
            gdf_final['ground_elev'] = ground_elevs
        
    # 9. Convert ground elevation to feet if DEM is in meters and not from cache
    if not is_cached and vrt_crs.linear_units == 'metre':
        print("[ingest] Converting DEM ground elevations from meters to feet...")
        gdf_final['ground_elev'] = gdf_final['ground_elev'] * 3.28084
        
    # Infer foundation height above ground in feet
    fd = gdf_final['foundation'].fillna('').astype(str).str.upper()
    found_ht_above_ground = pd.Series(1.0, index=gdf_final.index, dtype=float)
    found_ht_above_ground = found_ht_above_ground.where(~fd.str.contains('CRAWL'), 2.0)
    found_ht_above_ground = found_ht_above_ground.where(~(fd.str.contains('PILE') | fd.str.contains('PIER')), 6.0)
    
    # Absolute First Floor Elevation (FFE) above sea level in feet
    gdf_final['ffe'] = gdf_final['ground_elev'] + found_ht_above_ground
    
    # Map raw HCAD state class codes (property_use_cd) to pipeline land use categories
    hcad_lu_map = {
        # SFR
        'A1': 'SFR', 'A2': 'SFR', 'A3': 'SFR', 'A4': 'SFR', 'E1': 'SFR', 'Z2': 'SFR', 'Z3': 'SFR', 'Z4': 'SFR',
        # MFR
        'B1': 'MFR', 'B2': 'MFR', 'B3': 'MFR', 'B4': 'MFR', 'Z1': 'MFR',
        # HRR
        'Z5': 'HRR',
        # COM
        'F1': 'COM', 'O2': 'COM', 'X1': 'COM', 'X2': 'COM', 'X3': 'COM', 'X4': 'COM', 'X7': 'COM', 'XV': 'COM',
        # IND
        'F2': 'IND',
        # VAC
        'C1': 'VAC', 'C2': 'VAC', 'C3': 'VAC', 'O1': 'VAC'
    }
    mapped_land_use = gdf_final['property_use_cd'].astype(str).str.strip().map(hcad_lu_map).fillna('UNKNOWN')

    # 10. Map to standardized pipeline schema
    nsi_schema = {
        'bldg_id': gdf_final['HCAD_NUM'],
        'land_use': mapped_land_use,
        'stories': gdf_final['stories'].fillna(1).astype(int),
        'structure_val': pd.to_numeric(gdf_final['cama_replacement_cost'], errors='coerce').fillna(0.0).astype(float),
        'foundation': gdf_final['foundation'].fillna('Slab on Grade'),
        'found_ht': found_ht_above_ground,                     # foundation height above ground in feet (for damage engine)
        'ground_elev': gdf_final['ground_elev'],               # ground elevation in feet (from DEM)
        'ffe_el': gdf_final['ffe'],                            # absolute FFE above sea level in feet
        'geometry': centroids_projected                       # return centroids in DEM CRS
    }
    
    res_gdf = gpd.GeoDataFrame(nsi_schema, crs=vrt_crs)
    return _standardize_and_polygon_to_centroid(res_gdf)

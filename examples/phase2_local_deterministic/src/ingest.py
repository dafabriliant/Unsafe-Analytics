"""
ingest.py
=========
Read the HCAD local building inventory data and return a clean GeoDataFrame
with standardized attributes and point geometries (centroids).

Supports:
  1. Reading our synthetic GPKG dataset (default fallback).
  2. The real-world `get_hcad_geo` function which joins HCAD parcel shapefiles,
     residential building tables, stories from fixtures, and foundations from
     structural elements.
"""

from __future__ import annotations

from pathlib import Path
import geopandas as gpd
import pandas as pd
import numpy as np
import pyogrio
import time

from config import HCAD_CRS, ANALYSIS_CRS

# Standard columns expected by the damage engine
CORE_COLS = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "found_ht"]

def load_hcad(path: str | Path, crs_in: str = HCAD_CRS) -> gpd.GeoDataFrame:
    """
    Load HCAD local inventory data from GeoPackage/Shapefile (fallback).
    """
    path = Path(path)
    gdf = gpd.read_file(path)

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

    # Return all columns to preserve extra variables like ground_elev and absolute FFE
    return g

def filter_active_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter to only keep residential structures (SFR) with a maximum of 3 stories."""
    keep_lu = gdf["land_use"].str.upper().isin(["SFR"])
    
    # Ensure stories is numeric and check <= 3
    stories_num = pd.to_numeric(gdf["stories"], errors="coerce").fillna(1)
    keep_stories = stories_num <= 3
    
    keep = keep_lu & keep_stories
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] residential filter (SFR) & stories <= 3: "
          f"{n_after}/{n_before} kept, {n_before - n_after} filtered.")
    return gdf.loc[keep].copy()

# --------------------------------------------------------------------------
# Real-world HCAD Integration Functions
# --------------------------------------------------------------------------
def get_hcad_table_joined(parcel_path: str | Path,
                          building_path: str | Path,
                          fixtures_path: str | Path,
                          structural_path: str | Path) -> pd.DataFrame:
    """
    Load HCAD parcel identifiers and join building res, fixtures, and structural elements
    into a single flat pandas DataFrame (no geometry) to keep memory footprint minimal.
    """
    import gc
    print("[ingest] Loading spatial parcels attributes (no geometry)...")
    
    # 1. Load parcel attributes without geometry first (using columns=['HCAD_NUM'])
    df_parcels = pyogrio.read_dataframe(parcel_path, read_geometry=False, columns=['HCAD_NUM'], fid_as_index=True)
    df_parcels['HCAD_NUM'] = df_parcels['HCAD_NUM'].astype(str).str.strip()
    df_parcels = df_parcels.reset_index() # columns: ['fid', 'HCAD_NUM']
    
    # 2. Read building records in chunks of 50k to conserve memory
    res_use_cds = {
        'A1', 'A2', 'A3', 'A4', 'E1', 'Z2', 'Z3', 'Z4'  # SFR only
    }
    chunks = []
    for chunk in pd.read_csv(
        building_path, 
        sep='\t', 
        usecols=['acct', 'property_use_cd', 'bld_num', 'cama_replacement_cost'],
        dtype={'acct': str, 'property_use_cd': str, 'bld_num': float},
        encoding='latin1', 
        chunksize=50000
    ):
        chunk['property_use_cd'] = chunk['property_use_cd'].astype(str).str.strip().str.upper()
        chunk_filtered = chunk[chunk['property_use_cd'].isin(res_use_cds)].copy()
        chunks.append(chunk_filtered)
    
    df_bldg = pd.concat(chunks) if chunks else pd.DataFrame(columns=['acct', 'property_use_cd', 'bld_num', 'cama_replacement_cost'])
    df_bldg['acct'] = df_bldg['acct'].astype(str).str.strip()
    df_bldg['bld_num'] = df_bldg['bld_num'].fillna(1).astype(int)
    
    del chunks
    gc.collect()
    
    # 3. Extract number of stories from fixtures.txt line-by-line
    print("[ingest] Extracting story heights from fixtures line-by-line...")
    accts_res = set(df_bldg['acct'].unique())
    stories_dict = {}
    with open(fixtures_path, 'r', encoding='latin1') as f:
        header = f.readline().strip().split('\t')
        acct_idx = header.index('acct')
        bld_num_idx = header.index('bld_num')
        type_idx = header.index('type')
        units_idx = header.index('units')
        
        for line in f:
            parts = line.split('\t')
            if len(parts) > max(acct_idx, bld_num_idx, type_idx, units_idx):
                if parts[type_idx].strip() in ('STC', 'STY'):
                    acct_val = parts[acct_idx].strip()
                    if acct_val in accts_res:
                        try:
                            bld_num = int(float(parts[bld_num_idx].strip() or 1))
                            stories = float(parts[units_idx].strip() or 1.0)
                            stories_dict[(acct_val, bld_num)] = stories
                        except ValueError:
                            pass
                            
    # 4. Extract foundation type from structural_elem1.txt line-by-line
    print("[ingest] Extracting foundation codes from structural elements line-by-line...")
    found_dict = {}
    with open(structural_path, 'r', encoding='latin1') as f:
        header = f.readline().strip().split('\t')
        acct_idx = header.index('acct')
        bld_num_idx = header.index('bld_num')
        type_idx = header.index('type')
        cat_idx = header.index('category_dscr')
        
        for line in f:
            parts = line.split('\t')
            if len(parts) > max(acct_idx, bld_num_idx, type_idx, cat_idx):
                if parts[type_idx].strip() == 'FND':
                    acct_val = parts[acct_idx].strip()
                    if acct_val in accts_res:
                        try:
                            bld_num = int(float(parts[bld_num_idx].strip() or 1))
                            foundation = parts[cat_idx].strip()
                            found_dict[(acct_val, bld_num)] = foundation
                        except ValueError:
                            pass
                            
    # 5. Join building attributes by list comprehension mapping
    print("[ingest] Mapping attributes to building records...")
    bldg_keys = list(zip(df_bldg['acct'], df_bldg['bld_num']))
    df_bldg['stories'] = [stories_dict.get(k, pd.NA) for k in bldg_keys]
    df_bldg['foundation'] = [found_dict.get(k, pd.NA) for k in bldg_keys]
    
    del stories_dict
    del found_dict
    del bldg_keys
    del accts_res
    gc.collect()
    
    # Filter stories <= 3 immediately to reduce row count
    df_bldg['stories'] = pd.to_numeric(df_bldg['stories'], errors='coerce').fillna(1)
    df_bldg = df_bldg[df_bldg['stories'] <= 3].copy()
    
    # 6. Join parcels attributes
    print("[ingest] Joining spatial footprints attributes with tabular properties...")
    df_merged = df_parcels.merge(df_bldg, left_on='HCAD_NUM', right_on='acct', how='inner')
    
    del df_parcels
    del df_bldg
    gc.collect()
    
    return df_merged


def process_hcad_chunk_geom(df_chunk: pd.DataFrame,
                             parcel_path: str | Path) -> gpd.GeoDataFrame:
    """
    Read geometry for a specific subset chunk, convert to centroids immediately,
    and set ground elevations to 0.0 (no DEM data).
    """
    import gc
    
    fids_to_read = df_chunk['fid'].unique()
    gdf_parcels_geom = pyogrio.read_dataframe(parcel_path, columns=[], fids=fids_to_read, fid_as_index=True)
    gdf_parcels_geom = gdf_parcels_geom.reset_index()[['fid', 'geometry']]
    gdf_parcels_geom['geometry'] = gdf_parcels_geom.geometry.centroid
    
    parcel_crs = gdf_parcels_geom.crs
    gdf_final = gdf_parcels_geom.merge(df_chunk, on='fid', how='inner')
    
    del gdf_parcels_geom
    gc.collect()
    
    gdf_final = gpd.GeoDataFrame(gdf_final, geometry='geometry', crs=parcel_crs).to_crs(ANALYSIS_CRS)
    
    valid_mask = gdf_final.geometry.notna() & (~gdf_final.geometry.is_empty)
    gdf_final = gdf_final.loc[valid_mask].copy()
    
    gdf_final['ground_elev'] = 0.0
        
    fd_unique = gdf_final['foundation'].fillna('').unique()
    fd_ht_map = {}
    for val in fd_unique:
        val_upper = str(val).upper()
        if 'CRAWL' in val_upper:
            ht = 2.0
        elif 'PILE' in val_upper or 'PIER' in val_upper:
            ht = 6.0
        else:
            ht = 1.0
        fd_ht_map[val] = ht
        
    found_ht_above_ground = gdf_final['foundation'].fillna('').map(fd_ht_map).astype(float)
    gdf_final['ffe'] = found_ht_above_ground
    
    hcad_lu_map = {
        # SFR
        'A1': 'SFR', 'A2': 'SFR', 'A3': 'SFR', 'A4': 'SFR', 'E1': 'SFR', 'Z2': 'SFR', 'Z3': 'SFR', 'Z4': 'SFR',
        # MFR
        'B1': 'MFR', 'B2': 'MFR', 'B3': 'MFR', 'B4': 'MFR', 'Z1': 'MFR',
        # HRR
        'Z5': 'HRR'
    }
    prop_unique = gdf_final['property_use_cd'].fillna('').unique()
    prop_map = {val: hcad_lu_map.get(str(val).strip(), 'UNKNOWN') for val in prop_unique}
    mapped_land_use = gdf_final['property_use_cd'].fillna('').map(prop_map)

    # In-place column renaming and deletion to conserve memory
    gdf_final['bldg_id'] = gdf_final['HCAD_NUM']
    gdf_final['land_use'] = mapped_land_use
    gdf_final['stories'] = gdf_final['stories'].fillna(1).astype(int)
    gdf_final['structure_val'] = pd.to_numeric(gdf_final['cama_replacement_cost'], errors='coerce').fillna(0.0).astype(float)
    gdf_final['foundation'] = gdf_final['foundation'].fillna('Slab on Grade')
    gdf_final['found_ht'] = found_ht_above_ground
    gdf_final['ffe_el'] = gdf_final['ffe']
    
    keep_cols = ['bldg_id', 'land_use', 'stories', 'foundation', 'structure_val', 'found_ht', 'ground_elev', 'ffe_el', 'geometry']
    drop_cols = [col for col in gdf_final.columns if col not in keep_cols]
    gdf_final.drop(columns=drop_cols, inplace=True)
    
    gc.collect()
    
    return _standardize_and_polygon_to_centroid(gdf_final)


def get_hcad_geo(parcel_path: str | Path,
                 building_path: str | Path,
                 fixtures_path: str | Path,
                 structural_path: str | Path) -> gpd.GeoDataFrame:
    """
    Consolidate HCAD parcel shapefiles, buildings, stories from fixtures,
    and foundations from structural elements.
    Uses chunked processing internally to prevent Out Of Memory errors.
    """
    print("[ingest] Starting chunked spatial ingestion internally...")
    df_merged = get_hcad_table_joined(parcel_path, building_path, fixtures_path, structural_path)
    
    chunk_size = 200000
    total_features = len(df_merged)
    gdf_chunks = []
    
    for skip in range(0, total_features, chunk_size):
        df_chunk = df_merged.iloc[skip : skip + chunk_size].copy()
        gdf_chunk = process_hcad_chunk_geom(df_chunk, parcel_path)
        gdf_chunks.append(gdf_chunk)
        del df_chunk
        import gc
        gc.collect()
        
    res_gdf = pd.concat(gdf_chunks, ignore_index=True) if gdf_chunks else gpd.GeoDataFrame()
    res_gdf = gpd.GeoDataFrame(res_gdf, crs=gdf_chunks[0].crs if gdf_chunks else None)
    
    return res_gdf

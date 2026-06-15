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

def load_hgac(path: str | Path, crs_in: str = HGAC_CRS, csv_path: str | Path | None = None) -> gpd.GeoDataFrame:
    """
    Load HGAC local inventory data from GeoPackage (reused from Phase 2)
    and sample ground elevations from DEM tiles.
    """
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"HGAC source file not found at: {path}")
        
    gdf = gpd.read_file(path)

    if gdf.crs is None:
        gdf = gdf.set_crs(crs_in)

    gdf_centroid = _standardize_and_polygon_to_centroid(gdf)
    gdf_centroid = _sample_dem_elevations(gdf_centroid, csv_path)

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

def print_progress_bar(iteration, total, prefix='', suffix='', decimals=1, length=30, fill='█'):
    """Generate and display a custom text-based progress bar."""
    percent = ("{0:." + str(decimals) + "f}").format(100 * (iteration / float(total)))
    filled_length = int(length * iteration // total)
    bar = fill * filled_length + '-' * (length - filled_length)
    print(f'\r  {prefix} |{bar}| {percent}% {suffix}', end='', flush=True)

def _sample_dem_elevations(gdf: gpd.GeoDataFrame, csv_path: str | Path | None = None) -> gpd.GeoDataFrame:
    """Sample ground elevations from USGS DEM tiles and calculate absolute FFE."""
    import re
    import rasterio
    
    g = gdf.copy()
    
    if csv_path is None:
        csv_path = PATHS.data_dir / "data.csv"
    else:
        csv_path = Path(csv_path)
        
    cache_path = PATHS.data_dir / "ground_elevations.csv"
    use_cache = False
    
    if cache_path.exists():
        print(f"[ingest] Found cached ground elevations at {cache_path}. Loading...")
        try:
            cache_df = pd.read_csv(cache_path)
            cache_df["bldg_id"] = cache_df["bldg_id"].astype(str)
            # Merge cache
            g = g.merge(cache_df[["bldg_id", "ground_elev"]], on="bldg_id", how="left")
            g["ground_elev"] = g["ground_elev"].fillna(0.0)
            print("  Ground elevations successfully loaded from cache.")
            use_cache = True
        except Exception as e:
            print(f"  [Warning] Failed to load cache: {e}. Re-sampling from remote DEMs...")
            use_cache = False
    else:
        use_cache = False
        
    if not use_cache:
        print(f"[ingest] Cache not found or invalid. Parsing DEM tiles list from: {csv_path}", flush=True)
        if not csv_path.exists():
            print(f"  [Warning] DEM CSV path {csv_path} does not exist. Defaulting ground elevations to 0.0.", flush=True)
            g["ground_elev"] = 0.0
        else:
            df = pd.read_csv(csv_path, header=None)
            tiles = []
            for idx, row in df.iterrows():
                title = str(row[0])
                url = str(row[14])
                
                zone_match = re.search(r'Meter (\d+)', title)
                if zone_match:
                    zone = int(zone_match.group(1))
                else:
                    if 'one meter' in title.lower():
                        zone = 14 if ('x79' in title or 'x80' in title) else 15
                    else:
                        zone = 15 # default fallback
                        
                match = re.search(r'x(\d+)y(\d+)', title)
                if match:
                    x, y = int(match.group(1)), int(match.group(2))
                    tiles.append({
                        'url': url, 'zone': zone,
                        'xmin': x * 10000.0, 'xmax': (x + 1) * 10000.0,
                        'ymin': (y - 1) * 10000.0, 'ymax': y * 10000.0
                    })
            tiles_df = pd.DataFrame(tiles)
            
            print("  Mapping centroids to DEM tiles (projecting to UTM Zone 14 & 15)...", flush=True)
            gdf_14 = g.to_crs("EPSG:26914")
            gdf_15 = g.to_crs("EPSG:26915")
            
            # We will populate ground elevation in meters first
            ground_elev_m = np.zeros(len(g))
            
            # Map using vectorised bounding box checks
            sampled_total = 0
            t_start = time.time()
            
            unique_urls = tiles_df['url'].unique()
            total_tiles = len(unique_urls)
            print(f"  Starting remote sampling across {total_tiles} DEM tiles...", flush=True)
            print_progress_bar(0, total_tiles, prefix='Sampling DEM', suffix='Initializing...', length=30)
            
            for idx, url in enumerate(unique_urls):
                url_subset = tiles_df[tiles_df['url'] == url]
                if len(url_subset) == 0:
                    continue
                
                tile_def = url_subset.iloc[0]
                zone = tile_def['zone']
                xmin, xmax, ymin, ymax = tile_def['xmin'], tile_def['xmax'], tile_def['ymin'], tile_def['ymax']
                
                if zone == 14:
                    mask = (xmin <= gdf_14.geometry.x) & (gdf_14.geometry.x <= xmax) & (ymin <= gdf_14.geometry.y) & (gdf_14.geometry.y <= ymax)
                    coords = list(zip(gdf_14.geometry[mask].x, gdf_14.geometry[mask].y))
                    indices = np.where(mask)[0]
                else:
                    mask = (xmin <= gdf_15.geometry.x) & (gdf_15.geometry.x <= xmax) & (ymin <= gdf_15.geometry.y) & (gdf_15.geometry.y <= ymax)
                    coords = list(zip(gdf_15.geometry[mask].x, gdf_15.geometry[mask].y))
                    indices = np.where(mask)[0]
                    
                if len(coords) > 0:
                    # Remote sampling for this batch using vsicurl and 5-second connection/request timeouts
                    vsicurl_url = f"/vsicurl/{url}"
                    try:
                        with rasterio.Env(GDAL_HTTP_TIMEOUT=5, GDAL_HTTP_CONNECTTIMEOUT=5):
                            with rasterio.open(vsicurl_url) as src:
                                vals = [val[0] for val in src.sample(coords)]
                                vals = np.clip(vals, 0.0, None)
                                ground_elev_m[indices] = vals
                                sampled_total += len(vals)
                    except Exception as e:
                        pass
                
                # Update progress bar on each tile completion
                tile_name = Path(url).name[:25]
                print_progress_bar(idx + 1, total_tiles, prefix='Sampling DEM', suffix=f'({idx+1}/{total_tiles}) {tile_name}...', length=30)
                    
            print() # Print new line when progress bar completes
            print(f"  Completed remote sampling of {sampled_total} buildings. Total time: {time.time() - t_start:.2f}s", flush=True)
            
            # Convert meters to feet
            g["ground_elev"] = ground_elev_m * 3.28084
            
            # Cache results
            try:
                cache_df = g[["bldg_id", "ground_elev"]].copy()
                cache_df.to_csv(cache_path, index=False)
                print(f"  Saved ground elevations to cache: {cache_path}", flush=True)
            except Exception as e:
                print(f"  [Warning] Failed to save cache: {e}", flush=True)
                
    # Calculate absolute First Floor Elevation (ffe_el) above sea level in feet
    g["ffe_el"] = g["ground_elev"] + g["found_ht"]
    
    return g

def filter_active_structures(gdf: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Filter out vacant land/parcels or non-structures."""
    keep = gdf["land_use"].astype(str).str.upper() != "VAC"
    n_before, n_after = len(gdf), int(keep.sum())
    print(f"[ingest] active structures filter: "
          f"{n_after}/{n_before} kept, {n_before - n_after} vacant dropped.")
    return gdf.loc[keep].copy()

"""
hazard.py
=========
Link structures to flood hazard by sampling return-period depth grids from the FileGDB.
"""

from __future__ import annotations

from pathlib import Path
import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from config import PATHS, HAZ_CRS, RPS, HAZ_FILENAME, DEPTH_RASTER_UNITS, MTR_TO_FT

def sample_all_depths(gdf: gpd.GeoDataFrame) -> pd.DataFrame:
    """
    Sample flood depths from all return-period rasters in the FileGDB.

    Parameters
    ----------
    gdf : GeoDataFrame
        Point inventory (any CRS; will be reprojected to the hazard CRS).

    Returns
    -------
    pd.DataFrame
        DataFrame with index equal to the structure's 'bldg_id' (or 'fd_id')
        and columns equal to the return periods (e.g. '0_2', '01', '02', '10')
        holding depths in FEET.
    """
    g = gdf.copy()
    
    # Ensure there's a unique id column
    if "fd_id" not in g.columns:
        g["fd_id"] = g["bldg_id"]

    # We'll store series of fd_id/depth pairs for each return period
    depth_list = []

    gdb_path = PATHS.depth_raster
    print(f"[hazard] sampling {len(g):,} points across {len(RPS)} return periods...")

    def get_layer_conn(gdb_path, layer_name):
        gdb_path_obj = Path(gdb_path)
        if not gdb_path_obj.is_dir() and gdb_path_obj.suffix.lower() in ('.tif', '.tiff'):
            return str(gdb_path_obj)
        db_dir = gdb_path_obj.parent
        clipped_tif = db_dir / "BRAY_BAYOU_DATA" / f"harvey_grid_harris_{layer_name}.tif"
        if clipped_tif.exists():
            return str(clipped_tif)
        return f"OpenFileGDB:{gdb_path}:{layer_name}"

    # Dynamic CRS detection: open the first layer to inspect CRS
    first_layer_name = HAZ_FILENAME.format(rp=RPS[0])
    first_conn = get_layer_conn(gdb_path, first_layer_name)
    try:
        with rasterio.open(first_conn) as src:
            raster_crs = src.crs
            print(f"[hazard] Detected native raster CRS: {raster_crs}")
    except Exception as e:
        print(f"[hazard] WARNING: Could not detect raster CRS: {e}. Defaulting to {HAZ_CRS}")
        raster_crs = HAZ_CRS

    # Reproject points once to the raster CRS
    pts = g.to_crs(raster_crs)
    coords = [(geom.x, geom.y) for geom in pts.geometry]
    
    # Sort coordinates spatially to hit the GDAL block cache and bypass cache thrashing
    orig_indices = np.arange(len(g))
    coords_with_idx = [(coord, idx) for coord, idx in zip(coords, orig_indices)]
    coords_sorted_idx = sorted(
        coords_with_idx,
        key=lambda item: (int(item[0][0] / 10000), int(item[0][1] / 10000), item[0][0], item[0][1])
    )
    
    sorted_coords = [item[0] for item in coords_sorted_idx]
    sorted_indices = [item[1] for item in coords_sorted_idx]

    # Cache sampled depths by connection string to avoid duplicate raster reads
    sampled_cache = {}

    for rp in RPS:
        # Construct the connection string for OpenFileGDB
        # e.g. OpenFileGDB:/path/to/harvey_grid_harris.tif:Depth_01pct
        layer_name = HAZ_FILENAME.format(rp=rp)
        conn_str = get_layer_conn(gdb_path, layer_name)
        
        if conn_str in sampled_cache:
            print(f"  Reusing cached depths for return period {rp} ({layer_name})")
            depths = pd.Series(sampled_cache[conn_str], index=g["fd_id"], name=rp)
            depth_list.append(depths)
            continue
            
        try:
            with rasterio.open(conn_str) as src:
                nodata = src.nodata
                
                # Sample in spatially-sorted order
                sampled_sorted = [v[0] for v in src.sample(sorted_coords)]
                
                # Reconstruct original order
                sampled = np.zeros(len(g))
                sampled[sorted_indices] = sampled_sorted
                sampled = np.array(sampled, dtype="float64")
                
                # Clean NoData and negative values
                if nodata is not None:
                    sampled = np.where(sampled == nodata, 0.0, sampled)
                sampled = np.where(~np.isfinite(sampled), 0.0, sampled)
                sampled = np.clip(sampled, 0.0, None)
                
                # Convert to feet if raster is in meters
                if DEPTH_RASTER_UNITS == "m":
                    sampled = sampled * MTR_TO_FT
                    
                # Cache the cleaned, converted array
                sampled_cache[conn_str] = sampled
                
                depths = pd.Series(sampled, index=g["fd_id"], name=rp)
                depth_list.append(depths)
                print(f"  Sampled return period {rp} ({layer_name})")
        except Exception as e:
            # Fallback/warning if a specific layer is missing or fails to load
            print(f"  [hazard] WARNING: Failed to sample layer {layer_name}: {e}")
            # Insert zeros
            depths = pd.Series(0.0, index=g["fd_id"], name=rp)
            depth_list.append(depths)

    depth_df = pd.concat(depth_list, axis=1)

    # Filter to properties exposed to flooding (at least one depth > 0)
    # Keeping index consistent with input
    print(f"[hazard] total exposed structures: {len(depth_df[depth_df.sum(axis=1) > 0]):,} out of {len(g):,}")
    
    return depth_df

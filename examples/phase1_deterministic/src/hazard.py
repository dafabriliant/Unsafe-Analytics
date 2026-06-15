"""
hazard.py
=========
Link structures to flood hazard by sampling a depth raster at each NSI point.

IMPORTANT — units
-----------------
This function returns depths in the raster's NATIVE units (metres for the
Harvey PRIMo grid). It does NOT convert to feet. The single metre->feet
conversion happens once, downstream, in damage.py. Converting here as well is
the classic double-conversion bug that inflates damages ~3.3x.

We reproject the *points* into the raster CRS (cheap) rather than warping the
raster, and use nearest-cell sampling — the standard point-in-grid approach.

References
----------
- Point-in-grid depth assignment: UNSAFE exp.get_inundations / pnt_sample_depths
- Harvey grid CRS/units: NAD83, depths in metres NAVD88 (PRIMo hindcast)
"""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import rasterio


def sample_depths(gdf: gpd.GeoDataFrame, raster_path: str | Path,
                  out_col: str = "depth_raw") -> gpd.GeoDataFrame:
    """
    Sample flood depth from a raster at each structure location.

    Parameters
    ----------
    gdf : GeoDataFrame
        Point inventory (any CRS; will be reprojected to the raster CRS).
    raster_path : str or Path
        Path to the depth grid (GeoTIFF). Values in the raster's own units.
    out_col : str
        Name of the output depth column (native units, no conversion).

    Returns
    -------
    GeoDataFrame
        Copy of ``gdf`` with ``out_col`` added. NoData and negatives -> 0.
    """
    with rasterio.open(raster_path) as src:
        nodata = src.nodata
        # Reproject only the geometry series to save memory
        centroids = gdf.geometry.to_crs(src.crs)
        
        # Sort coordinates spatially to optimize GDAL block caching and minimize memory usage
        coords_with_idx = [((geom.x, geom.y), idx) for geom, idx in zip(centroids, range(len(centroids)))]
        coords_with_idx.sort(key=lambda item: (item[0][0], item[0][1]))
        
        sampled = np.zeros(len(gdf), dtype="float64")
        
        chunk_size = 50000
        for i in range(0, len(coords_with_idx), chunk_size):
            chunk = coords_with_idx[i : i + chunk_size]
            chunk_coords = [item[0] for item in chunk]
            chunk_indices = [item[1] for item in chunk]
            
            chunk_sampled = [val[0] for val in src.sample(chunk_coords)]
            sampled[chunk_indices] = chunk_sampled

    # Clean: NoData -> 0, negative depths -> 0 (no negative flooding).
    if nodata is not None:
        sampled = np.where(sampled == nodata, 0.0, sampled)
    sampled = np.where(~np.isfinite(sampled), 0.0, sampled)
    sampled = np.clip(sampled, 0.0, None)

    # Delay full copy until writing the final output column
    g = gdf.copy()
    g[out_col] = sampled
    n_wet = int((g[out_col] > 0).sum())
    print(f"[hazard] sampled {len(g):,} structures; {n_wet:,} have depth > 0.")
    return g

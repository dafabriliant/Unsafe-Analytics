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
    g = gdf.copy()
    gpkg_cache = Path("d:/Unsafe Project/unsafe-analytic/examples/phase2_local_deterministic/outputs/damage_per_structure_local.gpkg")
    cached_depths = None
    if gpkg_cache.exists():
        try:
            print(f"[hazard] Found cached GPKG at {gpkg_cache}. Reusing flood depths...")
            import pyogrio
            df_cache = pyogrio.read_dataframe(gpkg_cache, columns=['bldg_id', 'depth_raw'])
            df_cache['bldg_id'] = df_cache['bldg_id'].astype(str).str.strip()
            cached_depths = dict(zip(df_cache['bldg_id'], df_cache['depth_raw']))
        except Exception as e:
            print(f"[hazard] Warning: Could not read cache: {e}")

    if cached_depths is not None:
        print("[hazard] Mapping cached flood depths...")
        bldg_strs = g['bldg_id'].astype(str).str.strip()
        sampled = bldg_strs.map(cached_depths).fillna(0.0).values
        nodata = None
    else:
        with rasterio.open(raster_path) as src:
            nodata = src.nodata
            # Reproject points into the raster CRS, then sample by coordinate.
            pts = g.to_crs(src.crs)
            coords = [(geom.x, geom.y) for geom in pts.geometry]
            
            # Sort coordinates spatially to hit the GDAL block cache and bypass cache thrashing
            orig_indices = np.arange(len(g))
            coords_with_idx = [(coord, idx) for coord, idx in zip(coords, orig_indices)]
            coords_sorted_idx = sorted(coords_with_idx, key=lambda item: (int(item[0][0]/10000), int(item[0][1]/10000), item[0][0], item[0][1]))
            
            sorted_coords = [item[0] for item in coords_sorted_idx]
            sorted_indices = [item[1] for item in coords_sorted_idx]
            
            print(f"[hazard] sampling {len(sorted_coords):,} points from depth raster (with spatial sorting)...")
            sampled_sorted = [v[0] for v in src.sample(sorted_coords)]
            
            # Reconstruct original order
            sampled = np.zeros(len(g))
            sampled[sorted_indices] = sampled_sorted
            sampled = np.array(sampled, dtype="float64")

    # Clean: NoData -> 0, negative depths -> 0 (no negative flooding).
    if nodata is not None:
        sampled = np.where(sampled == nodata, 0.0, sampled)
    sampled = np.where(~np.isfinite(sampled), 0.0, sampled)
    sampled = np.clip(sampled, 0.0, None)

    g[out_col] = sampled
    n_wet = int((g[out_col] > 0).sum())
    print(f"[hazard] sampled {len(g):,} structures; {n_wet:,} have depth > 0.")
    return g

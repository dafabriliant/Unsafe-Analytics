"""
damage.py
=========
The deterministic calculation engine.

For every structure:
    depth_ft       = depth_raw * MTR_TO_FT        (single, explicit conversion)
    inundation_ft  = max(depth_ft - found_ht, 0)  (water *inside* the home)
    damage_frac    = DDF(inundation_ft, archetype)
    damage_usd     = damage_frac * val_struct

No Monte Carlo, no sampling — one number per structure (Phase 1 baseline).

References
----------
- Loss model L = D[x - ffe] * v : UNSAFE v0.1 technical docs, eq. (1)
- Single metre->feet conversion at this step only (see hazard.py note).
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

import ddf as ddf_mod
from config import MTR_TO_FT, DEPTH_RASTER_UNITS


def compute_damage(gdf: gpd.GeoDataFrame,
                   depth_col: str = "depth_raw",
                   depth_units: str = DEPTH_RASTER_UNITS) -> gpd.GeoDataFrame:
    """
    Compute deterministic flood damage for every structure (vectorised).

    Parameters
    ----------
    gdf : GeoDataFrame
        Inventory that already has ``depth_col`` (from hazard.sample_depths),
        plus found_ht, num_story, found_type, val_struct.
    depth_col : str
        Column holding sampled depth in raster-native units.
    depth_units : str
        "m" or "ft". If "m", convert once to feet here.

    Returns
    -------
    GeoDataFrame
        Copy with added columns:
        depth_ft, inundation_ft, ddf_key, damage_frac, damage_usd.
    """
    g = gdf.copy()

    # 1) depth in feet (US DDFs are in feet) — the ONE conversion point.
    if depth_units == "m":
        g["depth_ft"] = g[depth_col] * MTR_TO_FT
    elif depth_units == "ft":
        g["depth_ft"] = g[depth_col].astype(float)
    else:
        raise ValueError("depth_units must be 'm' or 'ft'.")

    # 2) water inside the home = flood depth - first-floor elevation, >= 0.
    found_ht = pd.to_numeric(g["found_ht"], errors="coerce").fillna(0.0)
    g["inundation_ft"] = (g["depth_ft"] - found_ht).clip(lower=0.0)

    # 3) assign each structure to a DDF curve (matching logic).
    g["ddf_key"] = ddf_mod.assign_ddf_key(g["num_story"], g["found_type"])

    # 4) interpolate damage fraction (vectorised per curve).
    # NACCS
    g["damage_frac"] = ddf_mod.damage_fraction_by_group(
        g["inundation_ft"], g["ddf_key"]
    )
    # Hazus
    g["damage_frac_hazus"] = ddf_mod.damage_fraction_by_group_hazus(
        g["inundation_ft"], g["ddf_key"]
    )

    # 5) dollars = fraction * value. Missing value -> 0 damage (flagged in QA).
    val = pd.to_numeric(g["val_struct"], errors="coerce").fillna(0.0)
    g["damage_usd"] = (g["damage_frac"] * val).round(2)
    g["damage_usd_hazus"] = (g["damage_frac_hazus"] * val).round(2)

    # Structures with no water get exactly zero (belt-and-braces).
    g.loc[g["inundation_ft"] <= 0, ["damage_frac", "damage_usd"]] = 0.0
    g.loc[g["inundation_ft"] <= 0, ["damage_frac_hazus", "damage_usd_hazus"]] = 0.0

    n_dam = int((g["damage_usd"] > 0).sum())
    n_dam_hazus = int((g["damage_usd_hazus"] > 0).sum())
    print(f"[damage] NACCS: {n_dam:,} structures sustain >$0 damage; "
          f"total = ${g['damage_usd'].sum():,.0f}.")
    print(f"[damage] Hazus: {n_dam_hazus:,} structures sustain >$0 damage; "
          f"total = ${g['damage_usd_hazus'].sum():,.0f}.")
    return g

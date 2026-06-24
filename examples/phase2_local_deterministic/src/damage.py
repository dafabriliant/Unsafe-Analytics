"""
damage.py
=========
The deterministic calculation engine for Phase 2.

For every structure:
    depth_ft       = depth_raw * MTR_TO_FT        (single, explicit conversion)
    found_ht       = inferred from foundation type (if missing)
    inundation_ft  = max(depth_ft - found_ht, 0)
    damage_frac    = DDF(inundation_ft, archetype)
    damage_usd     = damage_frac * structure_val
"""

from __future__ import annotations

import geopandas as gpd
import numpy as np
import pandas as pd

import ddf as ddf_mod
import mapping
from config import MTR_TO_FT, DEPTH_RASTER_UNITS

def compute_damage(gdf: gpd.GeoDataFrame,
                   depth_col: str = "depth_raw",
                   depth_units: str = DEPTH_RASTER_UNITS) -> gpd.GeoDataFrame:
    """
    Compute deterministic flood damage for every local structure (vectorised)
    using both USACE/NACCS and Hazus damage models.

    Parameters
    ----------
    gdf : GeoDataFrame
        Inventory that already has ``depth_col`` (from hazard.sample_depths),
        plus land_use, stories, foundation, structure_val.
    depth_col : str
        Column holding sampled depth in raster-native units.
    depth_units : str
        "m" or "ft". If "m", convert once to feet here.

    Returns
    -------
    GeoDataFrame
        Copy with added columns:
        depth_ft, inferred_found_ht, inundation_ft, ddf_key,
        damage_frac, damage_usd, damage_frac_hazus, damage_usd_hazus.
    """
    g = gdf.copy()

    # 1) depth in feet (US DDFs are in feet) — the ONE conversion point.
    if depth_units == "m":
        g["depth_ft"] = g[depth_col] * MTR_TO_FT
    elif depth_units == "ft":
        g["depth_ft"] = g[depth_col].astype(float)
    else:
        raise ValueError("depth_units must be 'm' or 'ft'.")

    # 2) infer first-floor elevation (found_ht) from foundation type if missing
    if "found_ht" in g.columns:
        g["inferred_found_ht"] = pd.to_numeric(g["found_ht"], errors="coerce").fillna(1.0)
    else:
        # Default slab on grade -> 1.0 ft
        # Crawlspace -> 2.0 ft
        # Piles / piers -> 6.0 ft
        fd = g["foundation"].fillna("").astype(str).str.upper()
        ffe = pd.Series(1.0, index=g.index, dtype=float)
        ffe = ffe.where(~fd.str.contains("CRAWL"), 2.0)
        ffe = ffe.where(~(fd.str.contains("PILE") | fd.str.contains("PIER")), 6.0)
        g["inferred_found_ht"] = ffe

    # 3) water inside the home = flood depth - foundation height, >= 0.
    g["inundation_ft"] = (g["depth_ft"] - g["inferred_found_ht"]).clip(lower=0.0)

    # 4) assign each structure to a DDF curve (mapping logic).
    g["ddf_key"] = mapping.assign_hcad_ddf_key(
        g["land_use"], g["stories"], g["foundation"], g["structure_val"]
    )

    # 5) interpolate damage fraction (vectorised per curve).
    # NACCS
    g["damage_frac"] = ddf_mod.damage_fraction_by_group(
        g["inundation_ft"], g["ddf_key"]
    )
    # Hazus
    g["damage_frac_hazus"] = ddf_mod.damage_fraction_by_group_hazus(
        g["inundation_ft"], g["ddf_key"]
    )

    # 6) dollars = fraction * value. Missing value -> 0 damage.
    val = pd.to_numeric(g["structure_val"], errors="coerce").fillna(0.0)
    g["damage_usd"] = (g["damage_frac"] * val).round(2)
    g["damage_usd_hazus"] = (g["damage_frac_hazus"] * val).round(2)

    # Structures with no water get exactly zero.
    g.loc[g["inundation_ft"] <= 0, ["damage_frac", "damage_usd"]] = 0.0
    g.loc[g["inundation_ft"] <= 0, ["damage_frac_hazus", "damage_usd_hazus"]] = 0.0

    n_dam = int((g["damage_usd"] > 0).sum())
    n_dam_hazus = int((g["damage_usd_hazus"] > 0).sum())
    print(f"[damage] NACCS: {n_dam:,} structures sustain >$0 damage; "
          f"total = ${g['damage_usd'].sum():,.0f}.")
    print(f"[damage] Hazus: {n_dam_hazus:,} structures sustain >$0 damage; "
          f"total = ${g['damage_usd_hazus'].sum():,.0f}.")
    return g

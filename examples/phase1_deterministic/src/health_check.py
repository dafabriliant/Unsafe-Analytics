"""
health_check.py
===============
"Data Health Check" for NSI records. Flags the three weak spots that most
commonly distort flood-damage estimates, BEFORE any damage is computed:

  1. found_ht   -> missing, negative, or implausibly large foundation heights
  2. occ/damcat -> residential/commercial classification conflicts
  3. val_struct -> null, non-positive, or suspiciously low structure values

It also reports unsupported foundation types (pier/pile), which UNSAFE's
ensemble.py drops *silently* — here we surface them instead.

The check is non-destructive: it returns the inventory with boolean flag
columns added plus a tidy summary, so you can decide what to exclude.

References
----------
- Inventory error types: Pollack et al. (2025) "Unrefined national building
  inventories can mislead risk assessments", Figure 1 (match types).
- Silent pier/pile drop: UNSAFE ensemble.py foundation filter.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import numpy as np

from config import (THRESHOLDS, RESIDENTIAL_DAMCAT, RESIDENTIAL_OCC_PREFIX,
                    SUPPORTED_FOUNDATIONS)

FLAG_COLS = [
    "flag_found_ht",
    "flag_occ_conflict",
    "flag_val_struct",
    "flag_unsupported_found",
]


def run_health_check(gdf: gpd.GeoDataFrame,
                     thresholds=THRESHOLDS) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """
    Flag suspect NSI records and return (annotated_gdf, summary_table).

    Parameters
    ----------
    gdf : GeoDataFrame
        Standardised NSI inventory (see ingest.CORE_COLS).
    thresholds : HealthThresholds
        Numeric cut-offs (see config.py).

    Returns
    -------
    annotated : GeoDataFrame
        Input with boolean FLAG_COLS + 'flag_any' + human-readable 'flag_reason'.
    summary : pd.DataFrame
        One row per check with counts and percentages.
    """
    g = gdf.copy()
    n = len(g)

    # --- 1. found_ht: missing / negative / implausibly high --------------
    fh = g["found_ht"]
    g["flag_found_ht"] = (
        fh.isna()
        | (fh < thresholds.found_ht_min)
        | (fh > thresholds.found_ht_suspicious_high)
    )

    # --- 2. residential/commercial classification conflict ---------------
    # occtype prefix should agree with st_damcat. A RES1 occtype paired with a
    # non-RES damage category (or vice-versa) is an internal inconsistency.
    occ_is_res = g["occtype"].str.startswith(RESIDENTIAL_OCC_PREFIX).fillna(False)
    dam_is_res = g["st_damcat"].str.upper().eq(RESIDENTIAL_DAMCAT).fillna(False)
    g["flag_occ_conflict"] = (occ_is_res & ~dam_is_res) | (~occ_is_res & dam_is_res)

    # --- 3. val_struct: null / non-positive / suspiciously low -----------
    vs = g["val_struct"]
    g["flag_val_struct"] = (
        vs.isna()
        | (vs <= thresholds.val_struct_critical)
        | (vs < thresholds.val_struct_suspicious_low)
    )

    # --- (bonus) unsupported foundation type (pier/pile) -----------------
    ft = g["found_type"].str.upper().fillna("")
    g["flag_unsupported_found"] = (~ft.isin(SUPPORTED_FOUNDATIONS)) & (ft != "")

    # --- roll-up ---------------------------------------------------------
    g["flag_any"] = g[FLAG_COLS].any(axis=1)
    
    # Vectorized computation of flag_reason to avoid MemoryError on large inventories
    reasons = pd.Series("", index=g.index, dtype=object)
    for col in FLAG_COLS:
        short_name = col.replace("flag_", "")
        mask = g[col]
        reasons = np.where(mask, np.where(reasons == "", short_name, reasons + ";" + short_name), reasons)
    g["flag_reason"] = reasons

    summary = _summarise(g, n)
    _print_summary(summary, n)
    return g, summary


def _summarise(g: gpd.GeoDataFrame, n: int) -> pd.DataFrame:
    rows = []
    labels = {
        "flag_found_ht": "Missing/suspicious found_ht",
        "flag_occ_conflict": "Residential/commercial conflict",
        "flag_val_struct": "Null/low val_struct",
        "flag_unsupported_found": "Unsupported foundation (pier/pile)",
    }
    for col, label in labels.items():
        cnt = int(g[col].sum())
        rows.append({"check": label, "n_flagged": cnt,
                     "pct": round(100 * cnt / n, 1) if n else 0.0})
    rows.append({"check": "ANY flag", "n_flagged": int(g["flag_any"].sum()),
                 "pct": round(100 * g["flag_any"].sum() / n, 1) if n else 0.0})
    return pd.DataFrame(rows)


def _print_summary(summary: pd.DataFrame, n: int) -> None:
    print("\n" + "=" * 56)
    print(f" NSI DATA HEALTH CHECK  ({n:,} structures)")
    print("=" * 56)
    for _, r in summary.iterrows():
        print(f"  {r['check']:<38} {r['n_flagged']:>7,}  ({r['pct']:>4}%)")
    print("=" * 56 + "\n")

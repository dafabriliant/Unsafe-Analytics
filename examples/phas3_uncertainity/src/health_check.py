"""
health_check.py
===============
Data Health Check for local building inventories. Flags three common weak spots
before damage calculations are performed:

  1. stories       -> missing, non-positive, or implausibly large floors
  2. land_use      -> unmapped or invalid land-use category classifications
  3. structure_val -> null, non-positive, or suspiciously low replacement values

Returns the inventory annotated with boolean flag columns plus a summary table.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd

from config import THRESHOLDS

VALID_LAND_USES = ("SFR", "MFR", "COM", "HRR", "IND", "VAC")

FLAG_COLS = [
    "flag_stories",
    "flag_land_use",
    "flag_structure_val",
]

def run_health_check(gdf: gpd.GeoDataFrame,
                      thresholds=THRESHOLDS) -> tuple[gpd.GeoDataFrame, pd.DataFrame]:
    """
    Flag suspect HGAC building records and return (annotated_gdf, summary_table).

    Parameters
    ----------
    gdf : GeoDataFrame
        Standardised HGAC inventory (see ingest.CORE_COLS).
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

    # --- 1. stories: missing / non-positive / implausibly high -----------
    st = g["stories"]
    g["flag_stories"] = (
        st.isna()
        | (st < thresholds.stories_min)
        | (st > thresholds.stories_suspicious_high)
    )

    # --- 2. land_use: unrecognized classification -----------------------
    lu = g["land_use"].fillna("").astype(str).str.upper()
    g["flag_land_use"] = ~lu.isin(VALID_LAND_USES)

    # --- 3. structure_val: null / non-positive / suspiciously low -------
    sv = g["structure_val"]
    g["flag_structure_val"] = (
        sv.isna()
        | (sv <= thresholds.val_struct_critical)
        | (sv < thresholds.val_struct_suspicious_low)
    )

    # --- roll-up ---------------------------------------------------------
    g["flag_any"] = g[FLAG_COLS].any(axis=1)
    g["flag_reason"] = g[FLAG_COLS].apply(
        lambda r: ";".join([c.replace("flag_", "") for c in FLAG_COLS if r[c]]),
        axis=1,
    )

    summary = _summarise(g, n)
    _print_summary(summary, n)
    return g, summary

def _summarise(g: gpd.GeoDataFrame, n: int) -> pd.DataFrame:
    rows = []
    labels = {
        "flag_stories": "Missing/suspicious building stories",
        "flag_land_use": "Unrecognized land-use classification",
        "flag_structure_val": "Null/low structure value",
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
    print(f" HGAC DATA HEALTH CHECK  ({n:,} structures)")
    print("=" * 56)
    for _, r in summary.iterrows():
        print(f"  {r['check']:<38} {r['n_flagged']:>7,}  ({r['pct']:>4}%)")
    print("=" * 56 + "\n")

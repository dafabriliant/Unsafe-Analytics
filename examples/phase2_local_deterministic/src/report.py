"""
report.py
=========
Phase 2 outputs:
  1. A summary report (Markdown) of total and per-archetype damages.
  2. A spatial file (GeoPackage) with damage per structure, in the analysis CRS.
  3. A CSV of flagged structures.
"""

from __future__ import annotations

from pathlib import Path
import geopandas as gpd
import pandas as pd

from config import ANALYSIS_CRS

def build_summary(damaged: gpd.GeoDataFrame,
                  flags_summary: pd.DataFrame | None = None) -> str:
    """
    Assemble a Markdown summary of the damage results.

    Parameters
    ----------
    damaged : GeoDataFrame
        Output of damage.compute_damage (has damage_usd, ddf_key, etc.).
    flags_summary : pd.DataFrame, optional
        Output of health_check.run_health_check (the summary table).

    Returns
    -------
    str
        Markdown text.
    """
    n = len(damaged)
    wet = damaged["inundation_ft"] > 0
    n_wet = int(wet.sum())
    total = damaged["damage_usd"].sum()
    mean_wet = damaged.loc[wet, "damage_usd"].mean() if n_wet else 0.0

    lines = []
    lines.append("# Phase 2 — HGAC Local Inventory Flood Damage Summary\n")
    lines.append(f"- Structures analysed: **{n:,}**")
    lines.append(f"- Structures flooded (inundation > 0 ft): **{n_wet:,}** "
                 f"({100*n_wet/n:.1f}%)" if n else "- Structures flooded: 0")
    lines.append(f"- **Total deterministic damage: ${total:,.0f}**")
    lines.append(f"- Mean damage per flooded structure: ${mean_wet:,.0f}\n")

    # By archetype (DDF key)
    lines.append("## Damage by archetype (DDF key)\n")
    by_key = (damaged.groupby("ddf_key")
              .agg(n=("damage_usd", "size"),
                   flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                   total_usd=("damage_usd", "sum"))
              .reset_index()
              .sort_values("total_usd", ascending=False))
    lines.append("| DDF key | structures | flooded | total $ |")
    lines.append("|---|---:|---:|---:|")
    for _, r in by_key.iterrows():
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | ${r['total_usd']:,.0f} |")
    lines.append("")

    # Top 5 most-damaged structures
    lines.append("## Top 5 most-damaged structures\n")
    top = damaged.nlargest(5, "damage_usd")[
        ["bldg_id", "ddf_key", "inundation_ft", "structure_val", "damage_usd"]
    ]
    lines.append("| bldg_id | ddf | inund_ft | value $ | damage $ |")
    lines.append("|---|---|---:|---:|---:|")
    for _, r in top.iterrows():
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['damage_usd']:,.0f} |")
    lines.append("")

    if flags_summary is not None:
        lines.append("## HGAC Inventory Data Health Check\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in flags_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 2 uses local HGAC building footprints mapped to standard USACE/NACCS curves. "
                 "The results are deterministic baseline estimates (no uncertainty propagation).\n")
    return "\n".join(lines)

def write_outputs(damaged: gpd.GeoDataFrame,
                  summary_md: str,
                  gpkg_path: str | Path,
                  summary_path: str | Path,
                  flags_gdf: gpd.GeoDataFrame | None = None,
                  flags_csv: str | Path | None = None) -> None:
    """
    Write the GeoPackage, the Markdown summary, and (optionally) flagged rows.

    The GeoPackage is reprojected to the analysis CRS (UTM 15N) so areas and
    distances are meaningful in downstream GIS work.
    """
    out = damaged.to_crs(ANALYSIS_CRS)
    p = Path(gpkg_path)
    if p.exists():
        try:
            p.unlink()
        except OSError:
            pass
    out.to_file(gpkg_path, layer="damage_per_structure", driver="GPKG")
    print(f"[report] wrote GeoPackage -> {gpkg_path}")

    Path(summary_path).write_text(summary_md, encoding="utf-8")
    print(f"[report] wrote summary    -> {summary_path}")

    if flags_gdf is not None and flags_csv is not None:
        flagged = flags_gdf.loc[flags_gdf["flag_any"]]
        cols = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "flag_reason"]
        try:
            flagged[cols].to_csv(flags_csv, index=False)
            print(f"[report] wrote {len(flagged):,} flagged rows -> {flags_csv}")
        except PermissionError:
            fallback_csv = Path(flags_csv).parent / f"{Path(flags_csv).stem}_fallback.csv"
            flagged[cols].to_csv(fallback_csv, index=False)
            print(f"[report] WARNING: Permission denied writing to {flags_csv} (likely open/locked). "
                  f"Wrote flagged rows to fallback file -> {fallback_csv}")

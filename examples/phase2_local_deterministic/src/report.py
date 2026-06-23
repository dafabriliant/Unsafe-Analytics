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
                  flags_summary: pd.DataFrame | None = None,
                  tract_stats: pd.DataFrame | None = None) -> str:
    """
    Assemble a Markdown summary of the damage results (NACCS vs. Hazus).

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

    total_hazus = damaged["damage_usd_hazus"].sum()
    mean_wet_hazus = damaged.loc[wet, "damage_usd_hazus"].mean() if n_wet else 0.0

    lines = []
    lines.append("# Phase 2 — HGAC Local Inventory Flood Damage Summary (NACCS vs. Hazus)\n")
    lines.append(f"- Structures analysed: **{n:,}**")
    lines.append(f"- Structures flooded (inundation > 0 ft): **{n_wet:,}** "
                 f"({100*n_wet/n:.1f}%)" if n else "- Structures flooded: 0")
    lines.append(f"- **Total NACCS damage: ${total:,.0f}**")
    lines.append(f"- Mean NACCS damage per flooded structure: ${mean_wet:,.0f}")
    lines.append(f"- **Total Hazus damage: ${total_hazus:,.0f}**")
    lines.append(f"- Mean Hazus damage per flooded structure: ${mean_wet_hazus:,.0f}")

    diff = total - total_hazus
    pct_diff = (diff / total_hazus * 100) if total_hazus else 0.0
    lines.append(f"- **Difference (NACCS - Hazus): ${diff:,.0f} ({pct_diff:+.1f}%)**\n")

    # By archetype (DDF key)
    lines.append("## Damage by archetype (DDF key)\n")
    by_key = (damaged.groupby("ddf_key")
              .agg(n=("damage_usd", "size"),
                   flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                   total_naccs=("damage_usd", "sum"),
                   total_hazus=("damage_usd_hazus", "sum"))
              .reset_index()
              .sort_values("total_naccs", ascending=False))
    lines.append("| DDF key | structures | flooded | NACCS total $ | Hazus total $ | Diff $ | Diff % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for _, r in by_key.iterrows():
        d_usd = r['total_naccs'] - r['total_hazus']
        p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                     f"${r['total_hazus']:,.0f} | ${d_usd:,.0f} | {p_diff:+.1f}% |")
    lines.append("")

    # Top 5 structures by inundation depth
    lines.append("## Top 5 Most-Damaged Structures by Inundation Depth (NACCS vs. Hazus)\n")
    top_inund = damaged.nlargest(5, "inundation_ft")[
        ["bldg_id", "ddf_key", "inundation_ft", "structure_val", "damage_usd", "damage_usd_hazus"]
    ]
    lines.append("| bldg_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for _, r in top_inund.iterrows():
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
    lines.append("")

    # Top 5 structures by damage value
    lines.append("## Top 5 Most-Damaged Structures by Damage Value (NACCS vs. Hazus)\n")
    top_val = damaged.nlargest(5, "damage_usd")[
        ["bldg_id", "ddf_key", "inundation_ft", "structure_val", "damage_usd", "damage_usd_hazus"]
    ]
    lines.append("| bldg_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for _, r in top_val.iterrows():
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
    lines.append("")

    # By Census Tract (top 10 ranking)
    if tract_stats is not None:
        lines.append("## Top 10 Census Tracts Ranked by Total NACCS Damage\n")
        lines.append("| Rank | Tract Name | GEOID | structures | flooded | NACCS total $ | Hazus total $ | Diff $ | Diff % |")
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
        top_10 = tract_stats.head(10)
        for _, r in top_10.iterrows():
            d_usd = r['total_naccs'] - r['total_hazus']
            p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
            lines.append(f"| {int(r['rank'])} | {r['NAMELSAD']} | {r['GEOID']} | {int(r['n']):,} | "
                         f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                         f"${r['total_hazus']:,.0f} | ${d_usd:,.0f} | {p_diff:+.1f}% |")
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
                  flags_csv: str | Path | None = None,
                  tracts_gdf: gpd.GeoDataFrame | None = None,
                  tract_stats: pd.DataFrame | None = None) -> None:
    """
    Write the GeoPackage, the Markdown summary, and (optionally) flagged rows.

    The GeoPackage is reprojected to the analysis CRS (UTM 15N) so areas and
    distances are meaningful in downstream GIS work.
    """
    out = damaged.copy()
    # Cast categories to string for file writing compatibility
    for col in out.columns:
        if isinstance(out[col].dtype, pd.CategoricalDtype):
            out[col] = out[col].astype(str)

    out = out.to_crs(ANALYSIS_CRS)
    p = Path(gpkg_path)
    if p.exists():
        try:
            p.unlink()
        except OSError:
            pass
    out.to_file(gpkg_path, layer="damage_per_structure", driver="GPKG", engine="pyogrio")
    print(f"[report] wrote GeoPackage -> {gpkg_path}")

    if tracts_gdf is not None and tract_stats is not None:
        print(f"[report] writing tracts_ranked layer to GPKG...")
        ranked_tracts = tracts_gdf.merge(tract_stats, on=["GEOID", "NAMELSAD"], how="left")
        ranked_tracts["rank"] = ranked_tracts["rank"].fillna(-1).astype(int)
        ranked_tracts["total_naccs"] = ranked_tracts["total_naccs"].fillna(0.0)
        ranked_tracts["total_hazus"] = ranked_tracts["total_hazus"].fillna(0.0)
        ranked_tracts["n"] = ranked_tracts["n"].fillna(0).astype(int)
        ranked_tracts["flooded"] = ranked_tracts["flooded"].fillna(0).astype(int)
        
        ranked_tracts_proj = ranked_tracts.to_crs(ANALYSIS_CRS)
        ranked_tracts_proj.to_file(gpkg_path, layer="tracts_ranked", driver="GPKG", mode="a", engine="pyogrio")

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

"""
report.py
=========
Phase 1 outputs:
  1. A summary report (Markdown) of total and per-archetype damages.
  2. A spatial file (GeoPackage) with damage per structure, in the analysis CRS.

References
----------
- Output CRS EPSG:32615 (UTM 15N): Doss-Gollin lab convention.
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

    total_hazus = damaged["damage_usd_hazus"].sum()
    mean_wet_hazus = damaged.loc[wet, "damage_usd_hazus"].mean() if n_wet else 0.0

    lines = []
    lines.append("# Phase 1 — Deterministic Flood Damage Summary (NACCS vs. Hazus)\n")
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
        ["fd_id", "ddf_key", "inundation_ft", "val_struct", "damage_usd", "damage_usd_hazus"]
    ]
    lines.append("| fd_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for _, r in top_inund.iterrows():
        lines.append(f"| {r['fd_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['val_struct']:,.0f} | "
                     f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
    lines.append("")

    # Top 5 structures by damage value
    lines.append("## Top 5 Most-Damaged Structures by Damage Value (NACCS vs. Hazus)\n")
    top_val = damaged.nlargest(5, "damage_usd")[
        ["fd_id", "ddf_key", "inundation_ft", "val_struct", "damage_usd", "damage_usd_hazus"]
    ]
    lines.append("| fd_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for _, r in top_val.iterrows():
        lines.append(f"| {r['fd_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['val_struct']:,.0f} | "
                     f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
    lines.append("")

    if flags_summary is not None:
        lines.append("## Data health check\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in flags_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 1 is deterministic (no uncertainty). "
                 "This run includes a direct comparison between USACE NACCS "
                 "and FEMA Hazus curves.\n")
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
    out.to_file(gpkg_path, layer="damage_per_structure", driver="GPKG")
    print(f"[report] wrote GeoPackage -> {gpkg_path}")

    Path(summary_path).write_text(summary_md, encoding="utf-8")
    print(f"[report] wrote summary    -> {summary_path}")

    if flags_gdf is not None and flags_csv is not None:
        flagged = flags_gdf.loc[flags_gdf["flag_any"]]
        cols = ["fd_id", "occtype", "st_damcat", "num_story", "found_type",
                "found_ht", "val_struct", "flag_reason"]
        flagged[cols].to_csv(flags_csv, index=False)
        print(f"[report] wrote {len(flagged):,} flagged rows -> {flags_csv}")


def build_summary_combined(by_key: pd.DataFrame,
                           flags_summary: pd.DataFrame | None,
                           total_structures: int,
                           total_flooded: int,
                           tract_stats: pd.DataFrame | None = None,
                           top_by_inundation: pd.DataFrame | None = None,
                           top_by_value: pd.DataFrame | None = None) -> str:
    """Assemble a combined summary Markdown across all chunks."""
    n = total_structures
    n_wet = total_flooded
    total = by_key["total_naccs"].sum()
    mean_wet = total / n_wet if n_wet else 0.0
    total_hazus = by_key["total_hazus"].sum()
    mean_wet_hazus = total_hazus / n_wet if n_wet else 0.0

    lines = []
    lines.append("# Phase 1 — Deterministic Flood Damage Summary (NACCS vs. Hazus)\n")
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
    by_key = by_key.sort_values("total_naccs", ascending=False)
    lines.append("| DDF key | structures | flooded | NACCS total $ | Hazus total $ | Diff $ | Diff % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for _, r in by_key.iterrows():
        d_usd = r['total_naccs'] - r['total_hazus']
        p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                     f"${r['total_hazus']:,.0f} | ${d_usd:,.0f} | {p_diff:+.1f}% |")
    # Top 5 structures by inundation depth
    if top_by_inundation is not None:
        lines.append("## Top 5 Most-Damaged Structures by Inundation Depth (NACCS vs. Hazus)\n")
        lines.append("| fd_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
        lines.append("|---|---|---:|---:|---:|---:|")
        for _, r in top_by_inundation.iterrows():
            lines.append(f"| {r['fd_id']} | {r['ddf_key']} | "
                         f"{r['inundation_ft']:.1f} | ${r['val_struct']:,.0f} | "
                         f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
        lines.append("")

    # Top 5 structures by damage value
    if top_by_value is not None:
        lines.append("## Top 5 Most-Damaged Structures by Damage Value (NACCS vs. Hazus)\n")
        lines.append("| fd_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
        lines.append("|---|---|---:|---:|---:|---:|")
        for _, r in top_by_value.iterrows():
            lines.append(f"| {r['fd_id']} | {r['ddf_key']} | "
                         f"{r['inundation_ft']:.1f} | ${r['val_struct']:,.0f} | "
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
        lines.append("## Data health check\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in flags_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 1 is deterministic (no uncertainty). "
                 "This run includes a direct comparison between USACE NACCS "
                 "and FEMA Hazus curves.\n")
    return "\n".join(lines)


def write_outputs_chunk(damaged: gpd.GeoDataFrame,
                        gpkg_path: str | Path,
                        flags_csv: str | Path | None = None,
                        gpkg_mode: str = "w",
                        csv_mode: str = "w",
                        csv_header: bool = True) -> None:
    """Write the chunked data to the output GeoPackage and flags CSV."""
    out = damaged.copy()
    # Cast categories to string for file writing compatibility
    for col in out.columns:
        if isinstance(out[col].dtype, pd.CategoricalDtype):
            out[col] = out[col].astype(str)
            
    out = out.to_crs(ANALYSIS_CRS)
    p = Path(gpkg_path)
    if gpkg_mode == "w" and p.exists():
        try:
            p.unlink()
        except OSError:
            pass
            
    out.to_file(gpkg_path, layer="damage_per_structure", driver="GPKG", mode=gpkg_mode, engine="pyogrio")
    
    if flags_csv is not None:
        flagged = out.loc[out["flag_any"].astype(bool)]
        if len(flagged) > 0:
            cols = ["fd_id", "occtype", "st_damcat", "num_story", "found_type",
                    "found_ht", "val_struct", "flag_reason"]
            flagged_df = flagged[cols].copy()
            flagged_df.to_csv(flags_csv, mode=csv_mode, header=csv_header, index=False)

"""
report.py
=========
Phase 2 outputs:
  1. A summary report (Markdown) of total and per-archetype damages comparing NACCS vs. Hazus.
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
    Assemble a Markdown summary of the damage results comparing USACE/NACCS vs. Hazus.

    Parameters
    ----------
    damaged : GeoDataFrame
        Output of damage.compute_damage (has damage_usd, damage_usd_hazus, ddf_key, etc.).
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
    lines.append("# Phase 2 — HCAD Local Inventory Flood Damage Summary (NACCS vs. Hazus)\n")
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
              .reset_index())
    # Sort categorically to match Phase 1 order
    key_order = ["1SNB", "2SNB", "1SWB", "2SWB"]
    by_key["ddf_key"] = pd.Categorical(by_key["ddf_key"], categories=key_order, ordered=True)
    by_key = by_key.sort_values("ddf_key")
    
    lines.append("| DDF key | structures | flooded | NACCS total $ | Hazus total $ | Diff $ | Diff % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for _, r in by_key.iterrows():
        d_usd = r['total_naccs'] - r['total_hazus']
        p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                     f"${r['total_hazus']:,.0f} | ${d_usd:,.0f} | {p_diff:+.1f}% |")
    lines.append("")

    # Top 5 most-damaged structures
    lines.append("## Top 5 most-damaged structures (NACCS vs. Hazus)\n")
    top = damaged.nlargest(5, "damage_usd")[
        ["bldg_id", "ddf_key", "inundation_ft", "structure_val", "damage_usd", "damage_usd_hazus"]
    ]
    lines.append("| bldg_id | ddf | inund_ft | value $ | NACCS damage $ | Hazus damage $ |")
    lines.append("|---|---|---:|---:|---:|---:|")
    for _, r in top.iterrows():
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['damage_usd']:,.0f} | ${r['damage_usd_hazus']:,.0f} |")
    lines.append("")

    if flags_summary is not None:
        lines.append("## HCAD Inventory Data Health Check\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in flags_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 2 uses local HCAD building footprints mapped to standard USACE/NACCS and Hazus curves. "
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
    out = damaged.copy()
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
        cols = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "flag_reason"]
        try:
            flagged[cols].to_csv(flags_csv, index=False)
            print(f"[report] wrote {len(flagged):,} flagged rows -> {flags_csv}")
        except PermissionError:
            fallback_csv = Path(flags_csv).parent / f"{Path(flags_csv).stem}_fallback.csv"
            flagged[cols].to_csv(fallback_csv, index=False)
            print(f"[report] WARNING: Permission denied writing to {flags_csv} (likely open/locked). "
                  f"Wrote flagged rows to fallback file -> {fallback_csv}")

def build_summary_combined(by_key: pd.DataFrame,
                           flags_summary: pd.DataFrame | None,
                           total_structures: int,
                           total_flooded: int) -> str:
    """Assemble a combined summary Markdown across all chunks comparing NACCS vs. Hazus."""
    n = total_structures
    n_wet = total_flooded
    total = by_key["total_naccs"].sum()
    mean_wet = total / n_wet if n_wet else 0.0
    total_hazus = by_key["total_hazus"].sum()
    mean_wet_hazus = total_hazus / n_wet if n_wet else 0.0

    lines = []
    lines.append("# Phase 2 — HCAD Local Inventory Flood Damage Summary (NACCS vs. Hazus)\n")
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
    # Sort categorically to match Phase 1 order
    key_order = ["1SNB", "2SNB", "1SWB", "2SWB"]
    by_key["ddf_key"] = pd.Categorical(by_key["ddf_key"], categories=key_order, ordered=True)
    by_key = by_key.sort_values("ddf_key")
    
    lines.append("| DDF key | structures | flooded | NACCS total $ | Hazus total $ | Diff $ | Diff % |")
    lines.append("|---|---:|---:|---:|---:|---:|---:|")
    for _, r in by_key.iterrows():
        d_usd = r['total_naccs'] - r['total_hazus']
        p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                     f"${r['total_hazus']:,.0f} | ${d_usd:,.0f} | {p_diff:+.1f}% |")
    lines.append("")

    if flags_summary is not None:
        lines.append("## HCAD Inventory Data Health Check\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in flags_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 2 uses local HCAD building footprints mapped to standard USACE/NACCS and Hazus curves. "
                 "The results are deterministic baseline estimates (no uncertainty propagation).\n")
    return "\n".join(lines)

def write_outputs_chunk(damaged: gpd.GeoDataFrame,
                        gpkg_path: str | Path,
                        flags_csv: str | Path | None = None,
                        gpkg_mode: str = "w",
                        csv_mode: str = "w",
                        csv_header: bool = True) -> None:
    """Write the chunked data to the output GeoPackage and flags CSV."""
    out = damaged.copy()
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
            
    out.to_file(gpkg_path, layer="damage_per_structure", driver="GPKG", mode=gpkg_mode)
    
    if flags_csv is not None:
        flagged = out.loc[out["flag_any"].astype(bool)]
        if len(flagged) > 0:
            cols = ["bldg_id", "land_use", "stories", "foundation", "structure_val", "flag_reason"]
            flagged_df = flagged[cols].copy()
            try:
                flagged_df.to_csv(flags_csv, mode=csv_mode, header=csv_header, index=False)
            except PermissionError:
                fallback_csv = Path(flags_csv).parent / f"{Path(flags_csv).stem}_fallback.csv"
                flagged_df.to_csv(fallback_csv, mode=csv_mode, header=csv_header, index=False)

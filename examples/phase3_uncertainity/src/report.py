"""
report.py
=========
Phase 3 reporting engine:
  - Compiles comparative stats under uncertainty (mean, median, 5th, 95th EAL).
  - Aggregates EAL results by archetype (DDF key).
  - Identifies top 5 most-damaged structures by Expected Annual Loss (EAL).
  - Outputs summary Markdown and CSV/Geopackage deliverables.
"""

from __future__ import annotations

from pathlib import Path
import pandas as pd
import numpy as np
import geopandas as gpd

def assign_archetype(stories: pd.Series, foundation: pd.Series) -> pd.Series:
    """Map building stories and foundation types to standard RES1 archetypes."""
    st = np.where(pd.to_numeric(stories, errors="coerce").fillna(1).astype(int) <= 1, "1S", "2S")
    fnd_map = {
        'Slab on Grade': 'S',
        'Crawlspace': 'C',
        'Basement': 'B'
    }
    fd_code = foundation.map(fnd_map).fillna("S")
    base = np.where(fd_code == "B", "WB", "NB")
    return pd.Series(np.char.add(st.astype(str), base.astype(str)), index=stories.index)

def build_summary(ensemble_df: pd.DataFrame,
                  base_df: gpd.GeoDataFrame,
                  health_summary: pd.DataFrame | None = None,
                  tracts_gdf: gpd.GeoDataFrame | None = None,
                  outputs_dir: Path | None = None) -> str:
    """
    Compile comparative summary of Expected Annual Loss (EAL) under uncertainty.
    """
    n = len(base_df)
    
    # 1. Total EAL statistics across SOWs
    sow_totals = ensemble_df.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum()
    # Scale to Millions of USD
    sow_totals_m = sow_totals / 1_000_000.0
    
    stats = []
    for ddf in ["hazus", "naccs"]:
        col = f"{ddf}_eal"
        m = sow_totals_m[col].mean()
        med = sow_totals_m[col].median()
        p5 = sow_totals_m[col].quantile(0.05)
        p95 = sow_totals_m[col].quantile(0.95)
        mean_eal_per_struct = (sow_totals[col].mean() / n) if n else 0.0
        stats.append({
            "DDF Ensemble": ddf.upper(),
            "Mean EAL ($M)": m,
            "Median EAL ($M)": med,
            "5th Percentile ($M)": p5,
            "95th Percentile ($M)": p95,
            "Mean EAL/Struct ($)": mean_eal_per_struct
        })
    stats_df = pd.DataFrame(stats)
    
    # 2. Structure level aggregation (Mean EAL per structure)
    mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
    
    # Associate base_df structures with archetypes
    base_df_copy = base_df.copy()
    base_df_copy["ddf_key"] = assign_archetype(base_df_copy["stories"], base_df_copy["foundation"])
    
    # Merge
    merged = base_df_copy.join(mean_eal, how="left")
    merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
    merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
    
    n_wet = int((merged["naccs_eal"] > 0).sum())
    
    # EAL by archetype
    by_key = (merged.groupby("ddf_key")
              .agg(n=("structure_val", "size"),
                   flooded=("naccs_eal", lambda s: int((s > 0).sum())),
                   total_naccs=("naccs_eal", "sum"),
                   total_hazus=("hazus_eal", "sum"),
                   total_val=("structure_val", "sum"))
              .reset_index()
              .sort_values("total_naccs", ascending=False))
    
    # Scale totals to Millions of USD
    by_key["total_naccs_m"] = by_key["total_naccs"] / 1_000_000.0
    by_key["total_hazus_m"] = by_key["total_hazus"] / 1_000_000.0
    by_key["diff_m"] = by_key["total_naccs_m"] - by_key["total_hazus_m"]
    by_key["pct_diff"] = (by_key["diff_m"] / by_key["total_hazus_m"] * 100).fillna(0.0)
    
    # Calculate EAL per structure (in dollars) and Expected Annual Damage Ratio (EADR %)
    by_key["naccs_eal_per_bldg"] = by_key["total_naccs"] / by_key["n"]
    by_key["hazus_eal_per_bldg"] = by_key["total_hazus"] / by_key["n"]
    by_key["naccs_eadr"] = np.where(by_key["total_val"] > 0, (by_key["total_naccs"] / by_key["total_val"]) * 100, 0.0)
    by_key["hazus_eadr"] = np.where(by_key["total_val"] > 0, (by_key["total_hazus"] / by_key["total_val"]) * 100, 0.0)

    # 3. Top 5 structures by EAL and Inundation Depth
    top_inund = merged.nlargest(5, "inundation_ft")[
        ["ddf_key", "structure_val", "inundation_ft", "naccs_eal", "hazus_eal"]
    ].reset_index()
    
    top_val = merged.nlargest(5, "naccs_eal")[
        ["ddf_key", "structure_val", "inundation_ft", "naccs_eal", "hazus_eal"]
    ].reset_index()
    
    # Build Markdown lines
    lines = []
    lines.append("# Phase 3 — Uncertainty Propagation Flood Damage Summary (EAL Comparison)\n")
    lines.append(f"- Structures analysed: **{n:,}**")
    lines.append(f"- Structures exposed to flooding (Mean EAL > 0): **{n_wet:,}** "
                 f"({100*n_wet/n:.1f}%)" if n else "- Structures exposed: 0")
    lines.append("")
    
    lines.append("## Total Expected Annual Loss (EAL) Statistics ($ Millions)")
    lines.append("| DDF Ensemble | Mean EAL ($M) | Median EAL ($M) | 5th Percentile ($M) | 95th Percentile ($M) | Mean EAL/Struct ($) |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for _, r in stats_df.iterrows():
        lines.append(f"| {r['DDF Ensemble']} | {r['Mean EAL ($M)']:.4f} | "
                     f"{r['Median EAL ($M)']:.4f} | {r['5th Percentile ($M)']:.4f} | "
                     f"{r['95th Percentile ($M)']:.4f} | ${r['Mean EAL/Struct ($)']:,.2f} |")
    lines.append("")
    
    # Differences
    mean_diff = stats_df.loc[1, "Mean EAL ($M)"] - stats_df.loc[0, "Mean EAL ($M)"]
    pct_mean_diff = (mean_diff / stats_df.loc[0, "Mean EAL ($M)"] * 100) if stats_df.loc[0, "Mean EAL ($M)"] else 0.0
    lines.append(f"• **Mean Model Difference (NACCS - Hazus): {mean_diff:+.4f} $M ({pct_mean_diff:+.1f}%)**\n")

    # By archetype (DDF key)
    lines.append("## Expected Annual Loss (EAL) by Archetype\n")
    lines.append("| DDF key | structures | flooded | NACCS Mean EAL ($M) | Hazus Mean EAL ($M) | NACCS EAL/Struct | Hazus EAL/Struct | Diff ($M) | Diff % |")
    lines.append("|---|---:|---:|---:|---:|---|---|---:|---:|")
    for _, r in by_key.iterrows():
        naccs_display = f"${r['naccs_eal_per_bldg']:,.0f} ({r['naccs_eadr']:.3f}%)"
        hazus_display = f"${r['hazus_eal_per_bldg']:,.0f} ({r['hazus_eadr']:.3f}%)"
        lines.append(f"| {r['ddf_key']} | {int(r['n']):,} | "
                     f"{int(r['flooded']):,} | {r['total_naccs_m']:.4f} | "
                     f"{r['total_hazus_m']:.4f} | {naccs_display} | "
                     f"{hazus_display} | {r['diff_m']:+.4f} | {r['pct_diff']:+.1f}% |")
    lines.append("")

    # Top 5 most-exposed structures by inundation depth
    lines.append("## Top 5 Most-Exposed Structures by Inundation Depth\n")
    lines.append("| bldg_id | ddf | 100-yr depth (ft) | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for _, r in top_inund.iterrows():
        diff_val = r['naccs_eal'] - r['hazus_eal']
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['naccs_eal']:,.0f} | ${r['hazus_eal']:,.0f} | ${diff_val:+,.0f} |")
    lines.append("")

    # Top 5 most-exposed structures by expected annual loss (EAL)
    lines.append("## Top 5 Most-Exposed Structures by Expected Annual Loss (EAL)\n")
    lines.append("| bldg_id | ddf | 100-yr depth (ft) | value $ | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for _, r in top_val.iterrows():
        diff_val = r['naccs_eal'] - r['hazus_eal']
        lines.append(f"| {r['bldg_id']} | {r['ddf_key']} | "
                     f"{r['inundation_ft']:.1f} | ${r['structure_val']:,.0f} | "
                     f"${r['naccs_eal']:,.0f} | ${r['hazus_eal']:,.0f} | ${diff_val:+,.0f} |")
    lines.append("")

    # By Census Tract (top 10 ranking by mean EAL sum)
    tract_stats = None
    if "GEOID" in merged.columns and "NAMELSAD" in merged.columns:
        tract_stats = (merged.groupby(["GEOID", "NAMELSAD"], dropna=False)
                       .agg(n=("naccs_eal", "size"),
                            flooded=("naccs_eal", lambda s: int((s > 0).sum())),
                            total_naccs=("naccs_eal", "sum"),
                            total_hazus=("hazus_eal", "sum"))
                       .reset_index()
                       .sort_values("total_naccs", ascending=False)
                       .reset_index(drop=True))
        tract_stats["rank"] = tract_stats.index + 1

    if tract_stats is not None:
        lines.append("## Top 10 Census Tracts Ranked by Total Expected Annual Loss (EAL)\n")
        lines.append("| Rank | Tract Name | GEOID | structures | flooded | NACCS Mean EAL ($) | Hazus Mean EAL ($) | Diff ($) | Diff % |")
        lines.append("|---|---|---|---:|---:|---:|---:|---:|---:|")
        top_10 = tract_stats.head(10)
        for _, r in top_10.iterrows():
            d_usd = r['total_naccs'] - r['total_hazus']
            p_diff = (d_usd / r['total_hazus'] * 100) if r['total_hazus'] else 0.0
            lines.append(f"| {int(r['rank'])} | {r['NAMELSAD']} | {r['GEOID']} | {int(r['n']):,} | "
                         f"{int(r['flooded']):,} | ${r['total_naccs']:,.0f} | "
                         f"${r['total_hazus']:,.0f} | ${d_usd:+,.0f} | {p_diff:+.1f}% |")
        lines.append("")

    if tracts_gdf is not None and tract_stats is not None and outputs_dir is not None:
        gpkg_path = outputs_dir / "phase3_tracts_ranked.gpkg"
        print(f"[report] Saving ranked tracts layer to {gpkg_path}...")
        ranked_tracts = tracts_gdf.merge(tract_stats, on=["GEOID", "NAMELSAD"], how="left")
        ranked_tracts["rank"] = ranked_tracts["rank"].fillna(-1).astype(int)
        ranked_tracts["total_naccs"] = ranked_tracts["total_naccs"].fillna(0.0)
        ranked_tracts["total_hazus"] = ranked_tracts["total_hazus"].fillna(0.0)
        ranked_tracts["n"] = ranked_tracts["n"].fillna(0).astype(int)
        ranked_tracts["flooded"] = ranked_tracts["flooded"].fillna(0).astype(int)
        
        from config import ANALYSIS_CRS
        ranked_tracts_proj = ranked_tracts.to_crs(ANALYSIS_CRS)
        ranked_tracts_proj.to_file(gpkg_path, layer="tracts_ranked", driver="GPKG", engine="pyogrio")

    if health_summary is not None:
        lines.append("## HGAC Inventory Data Health Check Summary\n")
        lines.append("| check | flagged | % |")
        lines.append("|---|---:|---:|")
        for _, r in health_summary.iterrows():
            lines.append(f"| {r['check']} | {int(r['n_flagged']):,} | {r['pct']}% |")
        lines.append("")

    lines.append("> Phase 3 runs 1,000 Monte Carlo simulation SOWs. "
                 "The results compare Expected Annual Loss (EAL) under parametric uncertainty "
                 "for the first-floor elevation (FFE) and structure value parameters.\n")
    
    return "\n".join(lines)

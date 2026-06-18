"""
run_phase3.py
=============
End-to-end Phase 3 pipeline with Monte Carlo uncertainty propagation.

Flow:
    1. Preprocess vulnerability curves (Hazus & NACCS raw CSVs to Parquet/JSON)
    2. Ingest local HGAC structures -> filter active -> run health check
    3. Sample multi-return period flood depths (10-yr, 50-yr, 100-yr, 500-yr)
    4. Execute damage engine: simulate 1,000 SOWs (FFE & structure values)
    5. Calculate Expected Annual Loss (EAL) via trapezoidal integration per SOW
    6. Save deliverables (base_df.pqt and ensemble.pqt)
    7. Generate and output comparative summary statistics

Run from package root:
    python examples/phas3_uncertainity/src/run_phase3.py
"""

from __future__ import annotations

import argparse
import sys
import os
from pathlib import Path
import pandas as pd
import geopandas as gpd
import numpy as np

# Ensure local src directory is in the path to import sibling files
sys.path.append(str(Path(__file__).resolve().parent))

from config import PATHS, HGAC_CRS, ANALYSIS_CRS, SOWS, COEF_VAR, RPS
from unsafe.ddfs import process_naccs, process_hazus
import ingest
import health_check
import hazard
import damage

def df_to_markdown(df: pd.DataFrame) -> str:
    """Convert a DataFrame to a markdown table string without optional dependencies."""
    cols = df.columns
    header = "| " + " | ".join(map(str, cols)) + " |"
    separator = "| " + " | ".join(["---"] * len(cols)) + " |"
    rows = []
    for _, row in df.iterrows():
        row_vals = []
        for val in row:
            if isinstance(val, (float, np.float64)):
                row_vals.append(f"{val:.4f}")
            else:
                row_vals.append(str(val))
        rows.append("| " + " | ".join(row_vals) + " |")
    return "\n".join([header, separator] + rows)

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Run Phase 3 pipeline with uncertainty propagation")
    parser.add_argument(
        "--limit", 
        type=int, 
        default=1000, 
        help="Limit the number of structures loaded (default: 1000). Set to 0 to run for all structures."
    )
    args = parser.parse_args()

    print("=" * 65)
    print(" STARTING PHASE 3: UNSAFE WITH UNCERTAINTY PROPAGATION")
    print("=" * 65)

    # 1. Preprocess vulnerability curves (Hazus and NACCS)
    print("\n[Step 1] Preprocessing vulnerability curves...")
    # process_naccs and process_hazus expect unzipped and interim directories
    try:
        process_naccs(PATHS.vuln_dir_uz, PATHS.vuln_dir_i)
        process_hazus(PATHS.vuln_dir_uz, PATHS.vuln_dir_i, unif_unc=0.3)
        print("  Vulnerability curves successfully processed.")
    except Exception as e:
        print(f"  [Error] Failed to process vulnerability curves: {e}")
        sys.exit(1)

    # 2. Ingest local HGAC building dataset
    print(f"\n[Step 2] Loading local HGAC dataset from: {PATHS.hgac_file}")
    gdf = ingest.load_hgac(PATHS.hgac_file, limit=args.limit)
    print(f"  Total raw structures loaded: {len(gdf):,}")

    # Filter out active structures
    gdf = ingest.filter_active_structures(gdf)
    
    # Run data health check
    gdf_checked, health_summary = health_check.run_health_check(gdf)

    # 3. Sample multi-RP flood depths
    print(f"\n[Step 3] Sampling multi-RP flood depths from FileGDB: {PATHS.depth_raster}")
    # Samples depths in feet for return periods: "0_2", "01", "02", "10"
    sampled_depth_df = hazard.sample_all_depths(gdf_checked)

    # Rename depth columns to represent years for EAL calculations
    # "0_2" -> 500, "01" -> 100, "02" -> 50, "10" -> 10
    print("[Step 3] Mapping return periods to year intervals...")
    year_cols = []
    for col in sampled_depth_df.columns:
        yr = str(round(100 / float(col.replace('_', '.'))))
        year_cols.append(yr)
    sampled_depth_df.columns = year_cols

    # Ensure depths are matching structure geometries and indices
    # Filter depth_df to match only structures that were ingested and checked
    sampled_depth_df = sampled_depth_df.loc[sampled_depth_df.index.isin(gdf_checked["bldg_id"])]

    # 4. Execute damage engine (generate 1,000 SOWs)
    print("\n[Step 4] Running Monte Carlo damage simulations...")
    ensemble_df = damage.compute_damage_ensemble(gdf_checked, sampled_depth_df)

    # 5. Save output deliverables
    print("\n[Step 5] Writing output deliverables to results...")
    # Base structure data with resolved spatial coordinates
    base_df = gdf_checked.set_index("bldg_id")
    # Reproject to Harris County analysis CRS (UTM 15N) for resolved spatial metadata
    base_df = base_df.to_crs(ANALYSIS_CRS)
    
    # Save base_df.pqt
    base_df.to_parquet(PATHS.base_df_pqt)
    print(f"  Saved base_df -> {PATHS.base_df_pqt}")

    # Save ensemble.pqt
    ensemble_df.to_parquet(PATHS.ensemble_pqt)
    print(f"  Saved ensemble database -> {PATHS.ensemble_pqt}")

    # 6. Generate comparative summary statistics
    print("\n[Step 6] Calculating comparative EAL summary statistics...")
    # Group by SOW index to get total EAL for Harris County/Houston for each state of the world
    sow_totals = ensemble_df.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum()
    
    # Scale totals to millions of USD
    sow_totals_m = sow_totals / 1_000_000.0

    stats = []
    for ddf in ["hazus", "naccs"]:
        col = f"{ddf}_eal"
        m = sow_totals_m[col].mean()
        med = sow_totals_m[col].median()
        p5 = sow_totals_m[col].quantile(0.05)
        p95 = sow_totals_m[col].quantile(0.95)
        stats.append({
            "DDF Ensemble": ddf.upper(),
            "Mean EAL ($M)": m,
            "Median EAL ($M)": med,
            "5th Percentile ($M)": p5,
            "95th Percentile ($M)": p95
        })
    stats_df = pd.DataFrame(stats)
    
    # Format stats table for console display
    print("\n" + "=" * 65)
    print(" COMPARATIVE SUMMARY STATISTICS FOR TOTAL EXPECTED ANNUAL LOSS ($M)")
    print("=" * 65)
    print(stats_df.to_string(index=False))
    print("=" * 65 + "\n")

    # Save Markdown report
    summary_md = f"""# Phase 3 Uncertainty Propagation Summary Report

## Data Health Check Summary
{df_to_markdown(health_summary)}

## EAL Comparative Statistics ($ Millions)
{df_to_markdown(stats_df)}

## Key Findings
- Evaluated **{len(gdf_checked):,}** active structures under uncertainty.
- Injected parametric uncertainty across **{SOWS}** States of the World (SOWs) using Monte Carlo simulation.
- Modeled First Floor Elevation (FFE) using a Triangular distribution conditioned on foundation type.
- Modeled Replacement Structure Value using a Normal distribution with a Coefficient of Variation (CV) of {COEF_VAR}.
- Calculated EAL values using a trapezoidal rule integration over return periods: 10, 50, 100, 500-year events.
- Saved full ensemble outputs to `{PATHS.ensemble_pqt.name}` and spatial structures base data to `{PATHS.base_df_pqt.name}`.
"""
    PATHS.summary_report.write_text(summary_md, encoding="utf-8")
    print(f"Summary report written to -> {PATHS.summary_report}")
    print("\n[run_phase3] Pipeline completed successfully.\n")

if __name__ == "__main__":
    main()

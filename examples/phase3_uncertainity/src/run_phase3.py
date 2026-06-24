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
import report
import report_pdf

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
    parser.add_argument(
        "--inventory",
        default=None,
        help="Path to input building inventory file (.gpkg or .geojson)"
    )
    parser.add_argument(
        "--suffix",
        default=None,
        help="Output suffix to distinguish reports and parquet files"
    )
    args = parser.parse_args()

    if args.suffix:
        PATHS.set_suffix(args.suffix)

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

    # 2. Ingest local building dataset
    inv_path = args.inventory or PATHS.hgac_file
    print(f"\n[Step 2] Loading dataset from: {inv_path}")
    gdf = ingest.load_hgac(inv_path, limit=args.limit)
    print(f"  Total raw structures loaded: {len(gdf):,}")

    # Filter out active structures
    gdf = ingest.filter_active_structures(gdf)
    
    # Keep only residential single & multi family structures
    gdf = ingest.filter_residential_structures(gdf)
    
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
    
    # Load Census Tracts for spatial ranking
    import geopandas as gpd
    tracts_gpkg = r"d:\Kuliahhh\SEMSTER 6\GIS\database\clipped_tract_bayou.gpkg"
    print(f"  Loading Census Tracts from {tracts_gpkg}...")
    tracts = gpd.read_file(tracts_gpkg)
    # Project tracts to match building inventory CRS dynamically (ANALYSIS_CRS)
    tracts_proj = tracts.to_crs(ANALYSIS_CRS)[["GEOID", "NAMELSAD", "geometry"]]
    
    # Perform spatial join to assign GEOID and NAMELSAD to each structure in base_df
    joined = gpd.sjoin(base_df, tracts_proj, how="left", predicate="within")
    base_df["GEOID"] = joined["GEOID"]
    base_df["NAMELSAD"] = joined["NAMELSAD"]
    
    # Save base_df.pqt
    base_df.to_parquet(PATHS.base_df_pqt)
    print(f"  Saved base_df -> {PATHS.base_df_pqt}")

    # Save ensemble.pqt
    ensemble_df.to_parquet(PATHS.ensemble_pqt)
    print(f"  Saved ensemble database -> {PATHS.ensemble_pqt}")

    # 6. Generate comparative summary statistics
    print("\n[Step 6] Calculating comparative EAL summary statistics...")
    summary_md = report.build_summary(ensemble_df, base_df, health_summary, tracts_gdf=tracts, outputs_dir=PATHS.outputs_dir)
    PATHS.summary_report.write_text(summary_md, encoding="utf-8")
    print(f"Summary report written to -> {PATHS.summary_report}")

    # Calculate tract stats for PDF report
    mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
    merged = base_df.join(mean_eal, how="left")
    merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
    merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
    tract_stats = (merged.groupby(["GEOID", "NAMELSAD"], dropna=False)
                   .agg(n=("naccs_eal", "size"),
                        flooded=("naccs_eal", lambda s: int((s > 0).sum())),
                        total_naccs=("naccs_eal", "sum"),
                        total_hazus=("hazus_eal", "sum"))
                   .reset_index()
                   .sort_values("total_naccs", ascending=False)
                   .reset_index(drop=True))
    tract_stats["rank"] = tract_stats.index + 1

    # 7. Generate premium multi-page PDF report with charts
    print("\n[Step 7] Generating premium PDF report with data visualizations...")
    report_name = f"phase3_summary_report_{args.suffix}.pdf" if args.suffix else "phase3_summary_report.pdf"
    pdf_path = PATHS.outputs_dir / report_name
    try:
        report_pdf.create_pdf_report(ensemble_df, base_df, health_summary, pdf_path, tract_stats=tract_stats)
    except Exception as e:
        print(f"[run_phase3] WARNING: Failed to generate PDF report: {e}")

    print("\n[run_phase3] Pipeline completed successfully.\n")

if __name__ == "__main__":
    main()

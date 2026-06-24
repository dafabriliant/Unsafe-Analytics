"""
run_phase2.py
=============
End-to-end Phase 2 deterministic flood-damage pipeline.

Flow:
    ingest HGAC  ->  filter active  ->  health check  ->  sample depths  ->  compute damage
                 ->  write GeoPackage + summary reports

Run from the package root:
    python src/run_phase2.py
"""

from __future__ import annotations

import argparse
import sys
import os
from pathlib import Path

# Ensure local src directory is in the path to import sibling files
sys.path.append(str(Path(__file__).resolve().parent))

from config import PATHS, DEPTH_RASTER_UNITS
import ingest
import health_check
import hazard
import damage
import report
import report_pdf

def main(hcad_path=None, depth_path=None, depth_units=DEPTH_RASTER_UNITS):
    import gc
    import pandas as pd
    import geopandas as gpd
    import numpy as np
    import pyogrio

    depth_path = depth_path or PATHS.depth_raster

    # Paths to the real HCAD files in the data folder
    data_dir = PATHS.root / "data"
    
    # Handle nested or flat unzipped folder structures dynamically
    real_parcel = data_dir / "Parcels_2025_Oct" / "Parcels_2025_Oct" / "Parcels.shp"
    if not real_parcel.exists():
        real_parcel = data_dir / "Parcels_2025_Oct" / "Parcels.shp"

    real_bldg = data_dir / "Real_building_land" / "building_res.txt"
    if not real_bldg.exists():
        real_bldg = data_dir / "Real_building_land" / "Real_building_land" / "building_res.txt"

    real_fixtures = data_dir / "Real_building_land" / "fixtures.txt"
    if not real_fixtures.exists():
        real_fixtures = data_dir / "Real_building_land" / "Real_building_land" / "fixtures.txt"

    real_structural = data_dir / "Real_building_land" / "structural_elem1.txt"
    if not real_structural.exists():
        real_structural = data_dir / "Real_building_land" / "Real_building_land" / "structural_elem1.txt"

    # Check if all real files exist (excluding VRT DEM which is no longer used)
    has_real_files = (
        real_parcel.exists() and 
        real_bldg.exists() and 
        real_fixtures.exists() and 
        real_structural.exists()
    )

    print(f"[run_phase2] Starting Phase 2 deterministic pipeline.")
    print(f"[run_phase2] File Diagnostics Check:")
    print(f"  - Parcels Shapefile: {'FOUND' if real_parcel.exists() else 'MISSING at ' + str(real_parcel)}")
    print(f"  - building_res.txt:  {'FOUND' if real_bldg.exists() else 'MISSING at ' + str(real_bldg)}")
    print(f"  - fixtures.txt:      {'FOUND' if real_fixtures.exists() else 'MISSING at ' + str(real_fixtures)}")
    print(f"  - structural_elem:   {'FOUND' if real_structural.exists() else 'MISSING at ' + str(real_structural)}")

    # Cache and VRT are no longer used for ground elevations
    cached_elevs = None

    chunk_size = 200000
    flooded_chunks = []
    dry_chunks = []
    by_key_accum = []
    flags_counts = {
        "flag_found_ht": 0,
        "flag_occ_conflict": 0,
        "flag_val_struct": 0,
        "flag_unsupported_found": 0,
        "flag_any": 0
    }
    
    first_write = True

    if has_real_files:
        print(f"[run_phase2] Real HCAD files detected! Loading real dataset in memory-safe chunks...")
        # 1) Ingest tabular files and join
        df_merged = ingest.get_hcad_table_joined(
            parcel_path=real_parcel,
            building_path=real_bldg,
            fixtures_path=real_fixtures,
            structural_path=real_structural
        )
        total_features = len(df_merged)
        print(f"[run_phase2] Total records to process: {total_features:,}")
        
        for skip in range(0, total_features, chunk_size):
            print(f"\n--- Processing structures {skip:,} to {min(skip + chunk_size, total_features):,} ---")
            df_chunk = df_merged.iloc[skip : skip + chunk_size].copy()
            
            # Ingest geometries for this chunk (no VRT/elevation cache needed)
            gdf = ingest.process_hcad_chunk_geom(df_chunk, real_parcel)
            del df_chunk
            gc.collect()
            
            # Filter active (mostly SFR & <=3, but kept for logging/audit consistency)
            gdf = ingest.filter_active_structures(gdf)
            if len(gdf) == 0:
                continue
                
            # Run data health check
            gdf, flags_summary = health_check.run_health_check(gdf)
            if flags_summary is not None:
                label_map = {
                    "Missing/suspicious found_ht": "flag_found_ht",
                    "Residential/commercial conflict": "flag_occ_conflict",
                    "Null/low val_struct": "flag_val_struct",
                    "Unsupported foundation (pier/pile)": "flag_unsupported_found",
                    "ANY flag": "flag_any"
                }
                for _, row in flags_summary.iterrows():
                    flag_name = label_map.get(row["check"])
                    if flag_name:
                        flags_counts[flag_name] += int(row["n_flagged"])
                        
            # Link to hazard (sample depth raster)
            gdf = hazard.sample_depths(gdf, depth_path, out_col="depth_raw")
            
            # Compute damage
            damaged = damage.compute_damage(gdf, depth_col="depth_raw", depth_units=depth_units)
            del gdf
            gc.collect()
            
            # Separate flooded and dry
            flooded = damaged[damaged["inundation_ft"] > 0].copy()
            dry = damaged[damaged["inundation_ft"] <= 0].copy()
            flooded_chunks.append(flooded)
            
            # Sample dry structures to keep map plotting memory low
            if len(dry) > 5000:
                dry_sample = dry.sample(n=5000, random_state=42)
            else:
                dry_sample = dry
            dry_chunks.append(dry_sample)
            
            # Aggregate stats
            chunk_by_key = damaged.groupby("ddf_key").agg(
                n=("damage_usd", "size"),
                flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                total_naccs=("damage_usd", "sum"),
                total_hazus=("damage_usd_hazus", "sum")
            ).reset_index()
            by_key_accum.append(chunk_by_key)
            
            # Write chunk outputs incrementally
            gpkg_mode = "w" if first_write else "a"
            csv_mode = "w" if first_write else "a"
            header = first_write
            
            report.write_outputs_chunk(
                damaged,
                gpkg_path=PATHS.out_gpkg,
                flags_csv=PATHS.out_flags,
                gpkg_mode=gpkg_mode,
                csv_mode=csv_mode,
                csv_header=header
            )
            
            first_write = False
            del damaged
            gc.collect()
            
        del df_merged
        gc.collect()
        
    else:
        # Fallback to the synthetic mock data
        hcad_path = hcad_path or PATHS.hcad_file
        print(f"[run_phase2] Real HCAD files not complete. Using synthetic mock data: {hcad_path}")
        gdf_mock = ingest.load_hcad(hcad_path)
        total_features = len(gdf_mock)
        print(f"[run_phase2] Total mock records to process: {total_features:,}")
        
        for skip in range(0, total_features, chunk_size):
            print(f"\n--- Processing mock structures {skip:,} to {min(skip + chunk_size, total_features):,} ---")
            gdf = gdf_mock.iloc[skip : skip + chunk_size].copy()
            
            gdf = ingest.filter_active_structures(gdf)
            if len(gdf) == 0:
                continue
                
            gdf, flags_summary = health_check.run_health_check(gdf)
            if flags_summary is not None:
                label_map = {
                    "Missing/suspicious found_ht": "flag_found_ht",
                    "Residential/commercial conflict": "flag_occ_conflict",
                    "Null/low val_struct": "flag_val_struct",
                    "Unsupported foundation (pier/pile)": "flag_unsupported_found",
                    "ANY flag": "flag_any"
                }
                for _, row in flags_summary.iterrows():
                    flag_name = label_map.get(row["check"])
                    if flag_name:
                        flags_counts[flag_name] += int(row["n_flagged"])
                        
            gdf = hazard.sample_depths(gdf, depth_path, out_col="depth_raw")
            damaged = damage.compute_damage(gdf, depth_col="depth_raw", depth_units=depth_units)
            del gdf
            gc.collect()
            
            flooded = damaged[damaged["inundation_ft"] > 0].copy()
            dry = damaged[damaged["inundation_ft"] <= 0].copy()
            flooded_chunks.append(flooded)
            
            if len(dry) > 5000:
                dry_sample = dry.sample(n=5000, random_state=42)
            else:
                dry_sample = dry
            dry_chunks.append(dry_sample)
            
            chunk_by_key = damaged.groupby("ddf_key").agg(
                n=("damage_usd", "size"),
                flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                total_naccs=("damage_usd", "sum"),
                total_hazus=("damage_usd_hazus", "sum")
            ).reset_index()
            by_key_accum.append(chunk_by_key)
            
            gpkg_mode = "w" if first_write else "a"
            csv_mode = "w" if first_write else "a"
            header = first_write
            
            report.write_outputs_chunk(
                damaged,
                gpkg_path=PATHS.out_gpkg,
                flags_csv=PATHS.out_flags,
                gpkg_mode=gpkg_mode,
                csv_mode=csv_mode,
                csv_header=header
            )
            
            first_write = False
            del damaged
            gc.collect()
            
        del gdf_mock
        gc.collect()

    # After loop: combine accumulated items
    print("\n--- Processing completed. Aggregating summary statistics... ---")
    
    all_flooded = pd.concat(flooded_chunks, ignore_index=True) if flooded_chunks else gpd.GeoDataFrame()
    all_dry = pd.concat(dry_chunks, ignore_index=True) if dry_chunks else gpd.GeoDataFrame()
    
    # Combined dataframe for report plotting
    report_gdf = pd.concat([all_flooded, all_dry], ignore_index=True)
    
    # Determine CRS from first chunk
    final_crs = "EPSG:32615"
    if flooded_chunks:
        final_crs = flooded_chunks[0].crs
    elif dry_chunks:
        final_crs = dry_chunks[0].crs
        
    report_gdf = gpd.GeoDataFrame(report_gdf, crs=final_crs)
    
    # Aggregate flag counts
    final_flags_rows = []
    labels_order = [
        ("Missing/suspicious found_ht", "flag_found_ht"),
        ("Residential/commercial conflict", "flag_occ_conflict"),
        ("Null/low val_struct", "flag_val_struct"),
        ("Unsupported foundation (pier/pile)", "flag_unsupported_found"),
        ("ANY flag", "flag_any")
    ]
    for label, flag_name in labels_order:
        cnt = flags_counts[flag_name]
        final_flags_rows.append({
            "check": label,
            "n_flagged": cnt,
            "pct": round(100 * cnt / total_features, 1) if total_features else 0.0
        })
    flags_summary_df = pd.DataFrame(final_flags_rows)
    
    # Print combined health check summary
    print("\n" + "=" * 56)
    print(f" HCAD DATA HEALTH CHECK (COMBINED) ({total_features:,} structures)")
    print("=" * 56)
    for _, r in flags_summary_df.iterrows():
        print(f"  {r['check']:<38} {r['n_flagged']:>7,}  ({r['pct']:>4}%)")
    print("=" * 56 + "\n")
    
    # 5) Outputs: summary markdown report
    combined_by_key = pd.concat(by_key_accum).groupby("ddf_key").sum().reset_index()
    summary_md = report.build_summary_combined(combined_by_key, flags_summary_df, total_features, len(all_flooded))
    with open(PATHS.out_summary, "w", encoding="utf-8") as f:
        f.write(summary_md)
    print(f"[report] wrote summary    -> {PATHS.out_summary}")
    
    # 6) Premium PDF report with charts
    try:
        report_pdf.create_pdf_report(report_gdf, flags_summary_df, PATHS.out_pdf)
    except PermissionError:
        print("[run_phase2] WARNING: Permission denied writing PDF. Please close phase2_summary_report.pdf if open.")
        
    print("\n[run_phase2] Done.")
    return report_gdf

def _cli():
    p = argparse.ArgumentParser(description="Phase 2 deterministic flood damage using HCAD local inventory")
    p.add_argument("--hcad", default=None, help="Path to HCAD .gpkg or shapefile (ignored if real tables exist)")
    p.add_argument("--depth", default=None, help="Path to depth grid .tif")
    p.add_argument("--depth-units", default=DEPTH_RASTER_UNITS,
                   choices=["m", "ft"], help="Units of the depth raster")
    return p.parse_args()

if __name__ == "__main__":
    args = _cli()
    main(args.hcad, args.depth, args.depth_units)

"""
run_phase1.py
=============
End-to-end Phase 1 deterministic flood-damage pipeline.

Flow:
    ingest NSI  ->  health check  ->  sample depths  ->  compute damage
                ->  write GeoPackage + summary report

Run from the package root:
    python src/run_phase1.py
    python src/run_phase1.py --nsi data/nsi_houston.geojson \\
                             --depth data/harvey_depth.tif --depth-units m

This is purely deterministic: no Monte Carlo, no probabilistic sampling.
"""

from __future__ import annotations

import argparse

from config import PATHS, DEPTH_RASTER_UNITS
import ingest
import health_check
import hazard
import damage
import report


def main(nsi_path=None, depth_path=None, depth_units=DEPTH_RASTER_UNITS):
    nsi_path = nsi_path or PATHS.nsi_file
    depth_path = depth_path or PATHS.depth_raster

    import pyogrio
    import geopandas as gpd
    import pandas as pd
    
    # Get total features
    info = pyogrio.read_info(nsi_path)
    total_features = info["features"]
    
    chunk_size = 200000
    
    # We will accumulate:
    # 1. Flooded structures (to keep for mapping and detailed reporting)
    flooded_chunks = []
    # 2. A sample of dry structures (for background context in the map)
    dry_chunks = []
    # 3. Accumulated stats for summary and charts
    by_archetype_accum = []
    # 4. Accumulated flags counts
    flags_counts = {
        "flag_found_ht": 0,
        "flag_occ_conflict": 0,
        "flag_val_struct": 0,
        "flag_unsupported_found": 0,
        "flag_any": 0
    }
    
    # Load Census Tracts for spatial ranking
    repo_root = PATHS.root.parents[2]
    tracts_gpkg = repo_root / "database" / "brays bayou.gpkg"
    print(f"Loading Census Tracts from {tracts_gpkg}...")
    tracts = gpd.read_file(tracts_gpkg)
    if tracts.crs is None:
        tracts.crs = "EPSG:4326"
    # Project tracts to match NSI CRS (EPSG:4326)
    tracts_nsi = tracts.to_crs("EPSG:4326")[["GEOID", "NAMELSAD", "geometry"]]
    tract_stats_accum = []
    
    # Overwrite the output files on the first chunk write, then append
    first_write = True
    
    print(f"Starting chunked processing of {total_features:,} structures (chunk size: {chunk_size:,})...")
    
    for skip in range(0, total_features, chunk_size):
        print(f"\n--- Processing structures {skip:,} to {min(skip + chunk_size, total_features):,} ---")
        
        # 1) Ingest chunk
        gdf = ingest.load_nsi(nsi_path, skip_features=skip, max_features=chunk_size)
        gdf = ingest.subset_residential(gdf)
        if len(gdf) == 0:
            continue
            
        # 2) Data health check (adds flag columns)
        gdf, flags_summary = health_check.run_health_check(gdf)
        # Accumulate flag counts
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
                    
        # 3) Link to hazard (sample depth raster)
        gdf = hazard.sample_depths(gdf, depth_path, out_col="depth_raw")
        
        # 4) Deterministic damage engine
        damaged = damage.compute_damage(gdf, depth_col="depth_raw", depth_units=depth_units)
        
        # Perform spatial join with census tracts to assign tract attributes to each structure
        joined = gpd.sjoin(damaged, tracts_nsi, how="left", predicate="within")
        damaged["GEOID"] = joined["GEOID"]
        damaged["NAMELSAD"] = joined["NAMELSAD"]
        
        # Accumulate tract-level stats for this chunk
        chunk_tract_stats = joined.groupby(["GEOID", "NAMELSAD"], dropna=False).agg(
            n=("damage_usd", "size"),
            flooded=("inundation_ft", lambda s: int((s > 0).sum())),
            total_naccs=("damage_usd", "sum"),
            total_hazus=("damage_usd_hazus", "sum")
        ).reset_index()
        tract_stats_accum.append(chunk_tract_stats)
        
        # Separate flooded vs dry to save memory
        flooded = damaged[damaged["inundation_ft"] > 0].copy()
        dry = damaged[damaged["inundation_ft"] <= 0].copy()
        
        flooded_chunks.append(flooded)
        dry_chunks.append(dry)
        
        # Aggregate stats by archetype (ddf_key) for this chunk
        chunk_by_key = damaged.groupby("ddf_key").agg(
            n=("damage_usd", "size"),
            flooded=("inundation_ft", lambda s: int((s > 0).sum())),
            total_naccs=("damage_usd", "sum"),
            total_hazus=("damage_usd_hazus", "sum")
        ).reset_index()
        by_archetype_accum.append(chunk_by_key)
        
        # Write outputs incrementally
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
 
     # After loop: combine accumulated items
    print("\n--- Processing completed. Aggregating summary statistics... ---")
    
    # Combine flooded structures and sample dry structures
    all_flooded = pd.concat(flooded_chunks, ignore_index=True) if flooded_chunks else gpd.GeoDataFrame()
    all_dry = pd.concat(dry_chunks, ignore_index=True) if dry_chunks else gpd.GeoDataFrame()
    
    # Combined dataframe for report plotting (flooded + dry sample, CRS EPSG:4326/WGS84)
    report_gdf = pd.concat([all_flooded, all_dry], ignore_index=True)
    report_gdf = gpd.GeoDataFrame(report_gdf, crs="EPSG:4326")
    
    # Aggregate flag counts into a dataframe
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
    print(f" NSI DATA HEALTH CHECK (COMBINED) ({total_features:,} structures)")
    print("=" * 56)
    for _, r in flags_summary_df.iterrows():
        print(f"  {r['check']:<38} {r['n_flagged']:>7,}  ({r['pct']:>4}%)")
    print("=" * 56 + "\n")
    
    # Combine tract statistics and calculate rank
    combined_tract_stats = pd.concat(tract_stats_accum).groupby(["GEOID", "NAMELSAD"], dropna=False).sum().reset_index()
    combined_tract_stats = combined_tract_stats.sort_values("total_naccs", ascending=False).reset_index(drop=True)
    combined_tract_stats["rank"] = combined_tract_stats.index + 1
    
    # Save the ranked tracts as a new layer in the output GPKG
    from config import ANALYSIS_CRS
    print(f"Saving ranked tracts layer 'tracts_ranked' to {PATHS.out_gpkg}...")
    ranked_tracts_gdf = tracts.merge(combined_tract_stats, on=["GEOID", "NAMELSAD"], how="left")
    ranked_tracts_gdf["rank"] = ranked_tracts_gdf["rank"].fillna(-1).astype(int)
    ranked_tracts_gdf["total_naccs"] = ranked_tracts_gdf["total_naccs"].fillna(0.0)
    ranked_tracts_gdf["total_hazus"] = ranked_tracts_gdf["total_hazus"].fillna(0.0)
    ranked_tracts_gdf["n"] = ranked_tracts_gdf["n"].fillna(0).astype(int)
    ranked_tracts_gdf["flooded"] = ranked_tracts_gdf["flooded"].fillna(0).astype(int)
    
    ranked_tracts_gdf = ranked_tracts_gdf.to_crs(ANALYSIS_CRS)
    ranked_tracts_gdf.to_file(PATHS.out_gpkg, layer="tracts_ranked", driver="GPKG", mode="a", engine="pyogrio")
    
    # 5) Outputs: summary markdown report
    combined_by_archetype = pd.concat(by_archetype_accum).groupby("ddf_key").sum().reset_index()
    
    if not all_flooded.empty:
        top_by_inundation = all_flooded.nlargest(5, "inundation_ft")[
            ["fd_id", "ddf_key", "inundation_ft", "val_struct", "damage_usd", "damage_usd_hazus"]
        ]
        top_by_value = all_flooded.nlargest(5, "damage_usd")[
            ["fd_id", "ddf_key", "inundation_ft", "val_struct", "damage_usd", "damage_usd_hazus"]
        ]
    else:
        top_by_inundation = None
        top_by_value = None

    summary_md = report.build_summary_combined(
        by_key=combined_by_archetype,
        flags_summary=flags_summary_df,
        total_structures=total_features,
        total_flooded=len(all_flooded),
        tract_stats=combined_tract_stats,
        top_by_inundation=top_by_inundation,
        top_by_value=top_by_value
    )
    with open(PATHS.out_summary, "w", encoding="utf-8") as f:
        f.write(summary_md)
    print(f"[report] wrote summary    -> {PATHS.out_summary}")
    
    # 6) Premium PDF report with charts
    import report_pdf
    report_pdf.create_pdf_report(report_gdf, flags_summary_df, PATHS.out_pdf, tract_stats=combined_tract_stats)

    print("\n[run_phase1] done.")
    return report_gdf


def _cli():
    p = argparse.ArgumentParser(description="Phase 1 deterministic flood damage")
    p.add_argument("--nsi", default=None, help="Path to NSI .geojson or .csv")
    p.add_argument("--depth", default=None, help="Path to depth grid .tif")
    p.add_argument("--depth-units", default=DEPTH_RASTER_UNITS,
                   choices=["m", "ft"], help="Units of the depth raster")
    return p.parse_args()


if __name__ == "__main__":
    args = _cli()
    main(args.nsi, args.depth, args.depth_units)

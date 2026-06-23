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

def main(hgac_path=None, depth_path=None, depth_units=DEPTH_RASTER_UNITS):
    depth_path = depth_path or PATHS.depth_raster

    # Paths to the real HCAD files in the data folder
    data_dir = PATHS.root / "data"
    real_parcel = data_dir / "Parcels_2025_Oct" / "Parcels_2025_Oct" / "Parcels.shp"
    real_bldg = data_dir / "Real_building_land" / "building_res.txt"
    real_fixtures = data_dir / "Real_building_land" / "fixtures.txt"
    real_structural = data_dir / "Real_building_land" / "structural_elem1.txt"
    real_vrt = data_dir / "houston_dem.vrt"

    # Check if all real files exist
    has_real_files = (
        real_parcel.exists() and 
        real_bldg.exists() and 
        real_fixtures.exists() and 
        real_structural.exists() and 
        real_vrt.exists()
    )

    print(f"[run_phase2] Starting Phase 2 deterministic pipeline.")
    
    if has_real_files:
        print(f"[run_phase2] Real HCAD and DEM files detected! Loading real dataset...")
        print(f"  Parcels:    {real_parcel}")
        print(f"  Buildings:  {real_bldg}")
        print(f"  VRT Index:  {real_vrt}")
        # 1) Ingest real dataset using joins and DEM VRT sampling
        gdf = ingest.get_hgac_geo(
            parcel_path=real_parcel,
            building_path=real_bldg,
            fixtures_path=real_fixtures,
            structural_path=real_structural,
            vrt_path=real_vrt
        )
    else:
        # Fallback to pre-compiled building footprint inventory
        hgac_path = hgac_path or PATHS.hgac_file
        print(f"[run_phase2] Raw HCAD tables not complete. Using pre-compiled real building footprint inventory: {hgac_path}")
        gdf = ingest.load_hgac(hgac_path)

    print(f"[run_phase2] Total records loaded: {len(gdf):,}")

    # 2) Filter active structures (exclude VAC landuse)
    gdf = ingest.filter_active_structures(gdf)

    # Load Census Tracts for spatial ranking
    import geopandas as gpd
    repo_root = PATHS.root.parents[2]
    tracts_gpkg = repo_root / "database" / "brays bayou.gpkg"
    print(f"Loading Census Tracts from {tracts_gpkg}...")
    tracts = gpd.read_file(tracts_gpkg)
    if tracts.crs is None:
        tracts.crs = "EPSG:4326"
    # Project tracts to match building inventory CRS dynamically
    tracts_proj = tracts.to_crs(gdf.crs)[["GEOID", "NAMELSAD", "geometry"]]
    
    # Perform spatial join to assign GEOID and NAMELSAD to each structure
    joined = gpd.sjoin(gdf, tracts_proj, how="left", predicate="within")
    gdf["GEOID"] = joined["GEOID"]
    gdf["NAMELSAD"] = joined["NAMELSAD"]

    # 3) Run local data health check (flags suspect records)
    gdf, flags_summary = health_check.run_health_check(gdf)

    # 4) Link to hazard (sample raster depths at building centroids)
    print(f"[run_phase2] Sampling flood depth raster: {depth_path}")
    gdf = hazard.sample_depths(gdf, depth_path, out_col="depth_raw")

    # 5) Compute damages using HGAC mapping rules and NACCS DDFs
    damaged = damage.compute_damage(gdf, depth_col="depth_raw", depth_units=depth_units)

    # Calculate tract ranking stats
    tract_stats = (damaged.groupby(["GEOID", "NAMELSAD"], dropna=False)
                   .agg(n=("damage_usd", "size"),
                        flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                        total_naccs=("damage_usd", "sum"),
                        total_hazus=("damage_usd_hazus", "sum"))
                   .reset_index()
                   .sort_values("total_naccs", ascending=False)
                   .reset_index(drop=True))
    tract_stats["rank"] = tract_stats.index + 1

    # 6) Write output GPKG, flags CSV, and Markdown report
    summary_md = report.build_summary(damaged, flags_summary, tract_stats=tract_stats)
    report.write_outputs(
        damaged, summary_md,
        gpkg_path=PATHS.out_gpkg,
        summary_path=PATHS.out_summary,
        flags_gdf=damaged,
        flags_csv=PATHS.out_flags,
        tracts_gdf=tracts,
        tract_stats=tract_stats
    )

    # 7) Compile premium multi-page PDF report with charts
    try:
        report_pdf.create_pdf_report(damaged, flags_summary, PATHS.out_pdf, tract_stats=tract_stats)
    except PermissionError:
        print("[run_phase2] WARNING: Permission denied writing PDF. Please close phase2_summary_report.pdf if open.")

    print("\n[run_phase2] Done.")
    return damaged

def _cli():
    p = argparse.ArgumentParser(description="Phase 2 deterministic flood damage using HGAC local inventory")
    p.add_argument("--hgac", default=None, help="Path to HGAC .gpkg or shapefile (ignored if real tables exist)")
    p.add_argument("--depth", default=None, help="Path to depth grid .tif")
    p.add_argument("--depth-units", default=DEPTH_RASTER_UNITS,
                   choices=["m", "ft"], help="Units of the depth raster")
    return p.parse_args()

if __name__ == "__main__":
    args = _cli()
    main(args.hgac, args.depth, args.depth_units)

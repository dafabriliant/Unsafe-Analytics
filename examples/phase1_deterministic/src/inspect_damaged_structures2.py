import geopandas as gpd
import pandas as pd
from pathlib import Path

def compare_stats():
    out1 = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/outputs/damage_per_structure.gpkg")
    out2 = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase2_local_deterministic/outputs/damage_per_structure_local.gpkg")
    
    for path, name in [(out1, "Phase 1"), (out2, "Phase 2")]:
        if not path.exists():
            print(f"{name} output does not exist at {path}")
            continue
        print(f"\n--- {name} Inundation Stats ---")
        gdf = gpd.read_file(path)
        wet = gdf[gdf["inundation_ft"] > 0]
        print(f"Total structures: {len(gdf)}")
        print(f"Flooded structures (>0): {len(wet)}")
        if len(wet) > 0:
            print("Summary of inundation_ft:")
            print(wet["inundation_ft"].describe())
            print("Summary of depth_raw:")
            print(wet["depth_raw"].describe())
            print("Summary of found_ht:")
            print(wet["found_ht"].astype(float).describe())
            print("Top 5 highest inundation_ft:")
            print(wet.nlargest(5, "inundation_ft")[["inundation_ft", "depth_raw", "found_ht"]])
        else:
            print("No flooded structures found.")

if __name__ == "__main__":
    compare_stats()

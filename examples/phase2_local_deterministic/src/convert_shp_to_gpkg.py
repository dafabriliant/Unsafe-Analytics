import sys
import argparse
from pathlib import Path
import geopandas as gpd

def main():
    parser = argparse.ArgumentParser(description="Convert a Shapefile into a GeoPackage (.gpkg)")
    parser.add_argument(
        "--input", 
        default="examples/phase2_local_deterministic/data/Parcels_2025_Oct/Parcels_2025_Oct/Parcels.shp", 
        help="Path to input Shapefile (default: examples/phase2_local_deterministic/data/Parcels_2025_Oct/Parcels_2025_Oct/Parcels.shp)"
    )
    parser.add_argument(
        "--output", 
        default="examples/phase2_local_deterministic/data/hgac_harris_county.gpkg", 
        help="Path to output GPKG (default: examples/phase2_local_deterministic/data/hgac_harris_county.gpkg)"
    )
    parser.add_argument(
        "--layer", 
        default="parcels", 
        help="Layer name in the GPKG file"
    )
    args = parser.parse_args()

    input_path = Path(args.input).resolve()
    output_path = Path(args.output).resolve()

    if not input_path.exists():
        print(f"Error: Input Shapefile not found at {input_path}")
        sys.exit(1)

    print(f"Reading Shapefile from {input_path}...")
    # pyogrio engine is extremely fast and memory-efficient
    gdf = gpd.read_file(input_path, engine="pyogrio")
    
    print(f"Loaded {len(gdf):,} features. Writing to GeoPackage at {output_path}...")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    gdf.to_file(output_path, layer=args.layer, driver="GPKG", engine="pyogrio")
    print("Conversion completed successfully!")

if __name__ == "__main__":
    main()

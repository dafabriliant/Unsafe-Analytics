import geopandas as gpd
import pandas as pd
from pathlib import Path

def inspect_structures():
    gpkg_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/outputs/damage_per_structure.gpkg")
    if not gpkg_path.exists():
        print("Error: GeoPackage does not exist.")
        return
        
    print("Reading GeoPackage...")
    gdf = gpd.read_file(gpkg_path)
    
    # Let's check the columns available
    print("Columns:", list(gdf.columns))
    
    # Filter to the structure IDs shown in the user's screenshot
    target_ids = [489360262, 489360221, 489360250, 489360253, 489360254]
    
    # Convert fd_id to numeric/string for matching
    gdf['fd_id_str'] = gdf['fd_id'].astype(str)
    target_ids_str = [str(x) for x in target_ids]
    
    matched = gdf[gdf['fd_id_str'].isin(target_ids_str)]
    
    if not matched.empty:
        print("\nMatched structures details:")
        cols_to_show = ['fd_id', 'geometry', 'depth_raw', 'depth_ft', 'found_ht', 'inundation_ft', 'damage_frac', 'damage_usd', 'val_struct']
        # check which columns exist
        existing_cols = [c for c in cols_to_show if c in matched.columns]
        pd.set_option('display.max_columns', None)
        pd.set_option('display.width', 1000)
        print(matched[existing_cols])
    else:
        print("\nCould not find the target structure IDs in the database. Showing top 5 highest inundation structures instead:")
        highest = gdf.nlargest(5, 'inundation_ft')
        existing_cols = [c for c in cols_to_show if c in highest.columns]
        print(highest[existing_cols])

if __name__ == "__main__":
    inspect_structures()

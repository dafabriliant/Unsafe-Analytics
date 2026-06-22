import geopandas as gpd
from pathlib import Path

def check_coords():
    gpkg_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/outputs/damage_per_structure.gpkg")
    if not gpkg_path.exists():
        print("GeoPackage does not exist.")
        return
        
    gdf = gpd.read_file(gpkg_path)
    target_ids = [489360221, 489360250, 489360253, 489360254, 489360262]
    
    # Convert to numeric/string
    gdf['fd_id_str'] = gdf['fd_id'].astype(str)
    target_ids_str = [str(x) for x in target_ids]
    
    matched = gdf[gdf['fd_id_str'].isin(target_ids_str)]
    if not matched.empty:
        # Convert to EPSG:4326 to get lat/lon
        matched_wgs84 = matched.to_crs("EPSG:4326")
        for _, row in matched_wgs84.iterrows():
            geom = row.geometry
            print(f"Structure ID: {row['fd_id']}, Lon: {geom.x:.6f}, Lat: {geom.y:.6f}, Depth Raw: {row['depth_raw']:.2f} ft, Inundation: {row['inundation_ft']:.2f} ft")
    else:
        print("No matched structures.")

if __name__ == "__main__":
    check_coords()

import rasterio
from pathlib import Path
import geopandas as gpd

def check_neighborhood():
    gdb_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
    conn_str = f"OpenFileGDB:{gdb_path}:Depth_01pct"
    
    gpkg_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/outputs/damage_per_structure.gpkg")
    if not gpkg_path.exists():
        print("GeoPackage does not exist.")
        return
        
    gdf = gpd.read_file(gpkg_path)
    target_ids = [489360221, 489360250, 489360253, 489360254, 489360262]
    
    gdf['fd_id_str'] = gdf['fd_id'].astype(str)
    target_ids_str = [str(x) for x in target_ids]
    
    matched = gdf[gdf['fd_id_str'].isin(target_ids_str)]
    if matched.empty:
        print("No matched structures found.")
        return
        
    with rasterio.open(conn_str) as src:
        # Reproject points to raster CRS
        centroids = matched.to_crs(src.crs)
        
        for _, row in centroids.iterrows():
            geom = row.geometry
            px, py = geom.x, geom.y
            
            # Get row, col in raster
            r, c = src.index(px, py)
            print(f"\nStructure ID: {row['fd_id']} (row: {r}, col: {c}, depth: {row['depth_raw']:.2f} ft)")
            
            # Read a 5x5 neighborhood around (r, c)
            # Window format: ((row_start, row_stop), (col_start, col_stop))
            window = ((r - 2, r + 3), (c - 2, c + 3))
            try:
                data = src.read(1, window=window)
                print("5x5 depth neighborhood (feet):")
                for row_data in data:
                    print("  [" + " ".join([f"{v:6.2f}" if v != src.nodata else "   N/A" for v in row_data]) + "]")
            except Exception as e:
                print("Error reading window:", e)

if __name__ == "__main__":
    check_neighborhood()

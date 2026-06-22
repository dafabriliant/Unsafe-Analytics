import rasterio
import geopandas as gpd
from pathlib import Path
from shapely.geometry import Point

def compare_rasters():
    # Coords of the structures in EPSG:4326
    coords = [
        (489360221, -95.381950, 29.713168),
        (489360250, -95.381583, 29.713095),
        (489360253, -95.381583, 29.713168),
        (489360254, -95.381509, 29.713095),
        (489360262, -95.381363, 29.713095)
    ]
    
    # Create GeoDataFrame in WGS84
    points = [Point(lon, lat) for _, lon, lat in coords]
    gdf = gpd.GeoDataFrame(geometry=points, crs="EPSG:4326")
    gdf['fd_id'] = [item[0] for item in coords]
    
    # Rasters to check
    # 1. New GDB raster (Depth_01pct)
    gdb1 = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
    conn1 = f"OpenFileGDB:{gdb1}:Depth_01pct"
    
    # 2. Original Harvey GDB raster
    gdb2 = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/Harvey_Depths_3m_Final.gdb")
    conn2 = f"OpenFileGDB:{gdb2}:Harvey_Depths_3m_v3"
    
    # 3. Clipped Harvey GeoTIFF in meters (if exists)
    tif_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/BRAY_BAYOU_DATA/Harvey_Depths_3m_v3.tif")
    
    # Sample from Raster 1
    print("\n--- Sampling from Raster 1: houston_grid_harris.gdb (Depth_01pct) (Units: feet) ---")
    try:
        with rasterio.open(conn1) as src:
            centroids = gdf.geometry.to_crs(src.crs)
            coords_list = [(geom.x, geom.y) for geom in centroids]
            sampled = [val[0] for val in src.sample(coords_list)]
            for i, val in enumerate(sampled):
                print(f"ID: {coords[i][0]} | Sampled Raw Value: {val:.2f} | Depth (ft): {val:.2f}")
    except Exception as e:
        print("Error sampling Raster 1:", e)
        
    # Sample from Raster 2
    print("\n--- Sampling from Raster 2: Harvey_Depths_3m_Final.gdb (Harvey_Depths_3m_v3) (Units: meters) ---")
    try:
        with rasterio.open(conn2) as src:
            centroids = gdf.geometry.to_crs(src.crs)
            coords_list = [(geom.x, geom.y) for geom in centroids]
            sampled = [val[0] for val in src.sample(coords_list)]
            for i, val in enumerate(sampled):
                # Mask nodata
                val_clean = 0.0 if val == src.nodata or val < 0 else val
                depth_ft = val_clean * 3.28084
                print(f"ID: {coords[i][0]} | Sampled Raw Value (m): {val:.2f} | Depth (ft): {depth_ft:.2f}")
    except Exception as e:
        print("Error sampling Raster 2:", e)
        
    # Sample from Raster 3 (clipped TIFF)
    if tif_path.exists():
        print(f"\n--- Sampling from Clipped GeoTIFF: {tif_path.name} (Units: meters) ---")
        try:
            with rasterio.open(tif_path) as src:
                centroids = gdf.geometry.to_crs(src.crs)
                coords_list = [(geom.x, geom.y) for geom in centroids]
                sampled = [val[0] for val in src.sample(coords_list)]
                for i, val in enumerate(sampled):
                    val_clean = 0.0 if val == src.nodata or val < 0 else val
                    depth_ft = val_clean * 3.28084
                    print(f"ID: {coords[i][0]} | Sampled Raw Value (m): {val:.2f} | Depth (ft): {depth_ft:.2f}")
        except Exception as e:
            print("Error sampling GeoTIFF:", e)

if __name__ == "__main__":
    compare_rasters()

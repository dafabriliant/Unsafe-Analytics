import rasterio
from pathlib import Path

def check_metadata():
    gdb_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
    conn_str = f"OpenFileGDB:{gdb_path}:Depth_01pct"
    
    try:
        with rasterio.open(conn_str) as src:
            print("Successfully opened Depth_01pct!")
            print("CRS:", src.crs)
            print("Units in CRS:", src.crs.linear_units if src.crs else "Unknown")
            print("Raster units tag:", src.units)
            print("Profile:", src.profile)
            print("Tags:", src.tags())
            # Let's check if there are band-level metadata
            print("Band 1 tags:", src.tags(1))
    except Exception as e:
        print("Error:", e)

if __name__ == "__main__":
    check_metadata()

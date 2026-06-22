import rasterio
import numpy as np
from pathlib import Path

def check_raster():
    gdb_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
    conn_str = f"OpenFileGDB:{gdb_path}:Depth_01pct"
    
    print("Opening raster:", conn_str)
    try:
        with rasterio.open(conn_str) as src:
            band = src.read(1)
            nodata = src.nodata
            
            # Mask nodata and zero/negative values
            valid_mask = (band != nodata) & np.isfinite(band) & (band > 0)
            valid_vals = band[valid_mask]
            
            print(f"Total cells: {band.size}")
            print(f"Valid flood cells (>0): {valid_vals.size}")
            if valid_vals.size > 0:
                print(f"Min depth: {valid_vals.min():.4f}")
                print(f"Max depth: {valid_vals.max():.4f}")
                print(f"Mean depth: {valid_vals.mean():.4f}")
                print(f"Median depth: {np.median(valid_vals):.4f}")
                print(f"90th percentile: {np.percentile(valid_vals, 90):.4f}")
                print(f"95th percentile: {np.percentile(valid_vals, 95):.4f}")
                print(f"99th percentile: {np.percentile(valid_vals, 99):.4f}")
            else:
                print("No valid flood cells > 0 found.")
    except Exception as e:
        print("Error reading raster:", e)

if __name__ == "__main__":
    check_raster()

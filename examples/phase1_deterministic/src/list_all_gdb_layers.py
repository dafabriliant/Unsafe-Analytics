from osgeo import gdal, ogr
from pathlib import Path

def list_layers():
    gdb_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
    
    print("Opening with GDAL...")
    try:
        ds = gdal.Open(str(gdb_path))
        if ds is not None:
            subdatasets = ds.GetSubDatasets()
            print(f"Total raster subdatasets found: {len(subdatasets)}")
            for i, sub in enumerate(subdatasets):
                print(f"  Raster {i}: {sub}")
        else:
            print("Failed to open GDB with GDAL.")
    except Exception as e:
        print("GDAL Error:", e)
        
    print("\nOpening with OGR...")
    try:
        ds_ogr = ogr.Open(str(gdb_path))
        if ds_ogr is not None:
            print(f"Total vector layers found: {ds_ogr.GetLayerCount()}")
            for i in range(ds_ogr.GetLayerCount()):
                layer = ds_ogr.GetLayer(i)
                print(f"  Vector {i}: {layer.GetName()} (Features: {layer.GetFeatureCount()})")
        else:
            print("Failed to open GDB with OGR.")
    except Exception as e:
        print("OGR Error:", e)

if __name__ == "__main__":
    list_layers()

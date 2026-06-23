import geopandas as gpd
import rasterio
import rasterio.mask
import pyogrio
from pathlib import Path
import os

def main():
    print("=" * 65)
    print(" STARTING BRAY'S BAYOU DATA CLIPPING ")
    print("=" * 65)
    
    # 1. Paths
    nb_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/database/brays bayou.gpkg")
    out_dir = Path("/Users/general/Documents/Azkal-Unsafe-Research/database/BRAY_BAYOU_DATA")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    nsi_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/Unsafe-Analytics/examples/phase1_deterministic/data/nsi_harris_county.geojson/nsi_sf.gpkg")
    hgac_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/Unsafe-Analytics/examples/phase2_local_deterministic/data/hgac_harris_county.gpkg")
    hcad_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/Unsafe-Analytics/examples/phase2_local_deterministic/data/Parcels_2025_Oct/Parcels_2025_Oct/Parcels.shp")
    gdb_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/database/Harvey_Depths_3m_Final.gdb")
    dem_path = Path("/Users/general/Documents/Azkal-Unsafe-Research/Unsafe-Analytics/examples/phase2_local_deterministic/data/houston_dem.vrt")
    harris_tif_path = "OpenFileGDB:/Users/general/Documents/Azkal-Unsafe-Research/database/harvey_grid_harris.gdb.tif:Depth_01pct"
    
    # 2. Load and dissolve Brays Bayou boundary
    print(f"Loading boundary layer from: {nb_path}")
    gdf_nb = gpd.read_file(nb_path)
    if gdf_nb.crs is None:
        gdf_nb.crs = "EPSG:4326"
    # Dissolve to a single MultiPolygon boundary
    nb_poly_geom = gdf_nb.geometry.union_all()
    nb_gdf_dissolved = gpd.GeoDataFrame(geometry=[nb_poly_geom], crs=gdf_nb.crs)
    print(f"Brays Bayou boundary dissolved. CRS: {gdf_nb.crs}")
    
    # Reproject dissolved boundary to WGS84 (EPSG:4326) for NSI/HGAC bbox reading
    nb_poly_wgs84 = nb_gdf_dissolved.to_crs("EPSG:4326").geometry.iloc[0]
    
    # 3. Clip NSI File
    print("\n[Step 1] Clipping NSI GeoJSON dataset...")
    nsi_out_1 = out_dir / "nsi_houston.geojson"
    nsi_out_2 = out_dir / "nsi_harris_county.geojson"
    
    print(f"Reading NSI features within boundary bbox...")
    # Read with bbox query to save memory/time
    gdf_nsi = pyogrio.read_dataframe(nsi_path, bbox=nb_poly_wgs84.bounds, layer="nsi_sf")
    print(f"Loaded {len(gdf_nsi):,} potential NSI features in bbox. Performing exact intersection clip...")
    gdf_nsi_clipped = gdf_nsi[gdf_nsi.geometry.intersects(nb_poly_wgs84)]
    print(f"Clipping done: {len(gdf_nsi_clipped):,} features kept.")
    
    print(f"Writing clipped NSI output to: {nsi_out_1}")
    gdf_nsi_clipped.to_file(nsi_out_1, driver="GeoJSON", engine="pyogrio")
    gdf_nsi_clipped.to_file(nsi_out_2, driver="GeoJSON", engine="pyogrio")
    
    # 4. Clip HGAC File
    print("\n[Step 2] Clipping HGAC building inventory...")
    hgac_out = out_dir / "hgac_harris_county.gpkg"
    print(f"Reading HGAC features within boundary bbox...")
    gdf_hgac = pyogrio.read_dataframe(hgac_path, bbox=nb_poly_wgs84.bounds, layer="parcels")
    print(f"Loaded {len(gdf_hgac):,} potential HGAC features in bbox. Performing exact intersection clip...")
    gdf_hgac_clipped = gdf_hgac[gdf_hgac.geometry.intersects(nb_poly_wgs84)]
    print(f"Clipping done: {len(gdf_hgac_clipped):,} features kept.")
    print(f"Writing clipped HGAC to: {hgac_out}")
    gdf_hgac_clipped.to_file(hgac_out, driver="GPKG", engine="pyogrio")
    
    # 5. Clip HCAD File
    print("\n[Step 3] Clipping HCAD parcels database...")
    hcad_out = out_dir / "hcad_harris_county.gpkg"
    print(f"Reading HCAD features...")
    
    hcad_info = pyogrio.read_info(hcad_path)
    hcad_crs = hcad_info["crs"]
    nb_poly_hcad = nb_gdf_dissolved.to_crs(hcad_crs).geometry.iloc[0]
    
    print("Reading HCAD features within boundary bbox...")
    gdf_hcad = pyogrio.read_dataframe(hcad_path, bbox=nb_poly_hcad.bounds)
    print(f"Loaded {len(gdf_hcad):,} potential HCAD features in bbox. Performing exact intersection clip...")
    gdf_hcad_clipped = gdf_hcad[gdf_hcad.geometry.intersects(nb_poly_hcad)]
    print(f"Clipping done: {len(gdf_hcad_clipped):,} features kept.")
    print(f"Writing clipped HCAD to: {hcad_out}")
    gdf_hcad_clipped.to_file(hcad_out, driver="GPKG", engine="pyogrio")
    
    # 6. Clip Depth GDB Raster
    print("\n[Step 4] Clipping Harvey Depth GDB Raster layer...")
    depth_out = out_dir / "Harvey_Depths_3m_v3.tif"
    conn_str = f"OpenFileGDB:{gdb_path}:Harvey_Depths_3m_v3"
    
    try:
        with rasterio.open(conn_str) as src:
            nb_poly_raster = nb_gdf_dissolved.to_crs(src.crs).geometry.values
            print(f"Raster CRS: {src.crs}. Bounding box crop in progress...")
            out_image, out_transform = rasterio.mask.mask(src, nb_poly_raster, crop=True)
            
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })
            print(f"Writing clipped depth GeoTIFF to: {depth_out}")
            with rasterio.open(depth_out, "w", **out_meta) as dest:
                dest.write(out_image)
    except Exception as e:
        print(f"[Warning] Failed to clip depth GDB raster: {e}")
            
    # 7. Clip DEM VRT Raster
    print("\n[Step 5] Clipping DEM virtual raster...")
    dem_out = out_dir / "houston_dem.tif"
    
    try:
        with rasterio.open(str(dem_path)) as src:
            nb_poly_dem = nb_gdf_dissolved.to_crs(src.crs).geometry.values
            print(f"DEM CRS: {src.crs}. Bounding box crop in progress...")
            out_image, out_transform = rasterio.mask.mask(src, nb_poly_dem, crop=True)
            
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })
            print(f"Writing clipped DEM GeoTIFF to: {dem_out}")
            with rasterio.open(dem_out, "w", **out_meta) as dest:
                dest.write(out_image)
    except Exception as e:
        print(f"[Warning] Failed to clip DEM virtual raster: {e}")
            
    # 8. Clip Harris TIFF Rasters (all 4 return periods for Phase 3)
    print("\n[Step 6] Clipping Harvey Harris Return Period rasters...")
    rps = ["0_2", "01", "02", "10"]
    for rp in rps:
        layer_name = f"Depth_{rp}pct"
        harris_conn = f"OpenFileGDB:/Users/general/Documents/Azkal-Unsafe-Research/database/harvey_grid_harris.gdb.tif:{layer_name}"
        harris_out = out_dir / f"harvey_grid_harris_{layer_name}.tif"
        
        try:
            with rasterio.open(harris_conn) as src:
                nb_poly_harris = nb_gdf_dissolved.to_crs(src.crs).geometry.values
                print(f"Harris {layer_name} CRS: {src.crs}. Bounding box crop in progress...")
                out_image, out_transform = rasterio.mask.mask(src, nb_poly_harris, crop=True)
                
                out_meta = src.meta.copy()
                out_meta.update({
                    "driver": "GTiff",
                    "height": out_image.shape[1],
                    "width": out_image.shape[2],
                    "transform": out_transform
                })
                print(f"Writing clipped Harris {layer_name} GeoTIFF to: {harris_out}")
                with rasterio.open(harris_out, "w", **out_meta) as dest:
                    dest.write(out_image)
                    
                # Create a backward-compatible copy for Phase 1 and Phase 2 config defaults
                if layer_name == "Depth_01pct":
                    conv_out = out_dir / "harvey_grid_harris_converted.tif"
                    print(f"Creating backward compatibility copy at: {conv_out}")
                    with rasterio.open(conv_out, "w", **out_meta) as dest_conv:
                        dest_conv.write(out_image)
        except Exception as e:
            print(f"[Warning] Failed to clip Harris {layer_name} GeoTIFF raster: {e}")
            
    print("\n" + "=" * 65)
    print(" CLIPPING COMPLETE! ALL OUTPUTS SAVED IN database/BRAY_BAYOU_DATA")
    print("=" * 65)

if __name__ == "__main__":
    main()

import geopandas as gpd
import rasterio
import rasterio.mask
from pathlib import Path
import os

def main():
    print("=" * 65)
    # 1. Paths
    nb_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\kx-houston-texas-neighborhoods-SHP\houston-texas-neighborhoods.shp")
    out_dir = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\houston_data")
    out_dir.mkdir(parents=True, exist_ok=True)
    
    nsi_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\nsi_harris_county.geojson")
    hgac_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\Unsafe-Analytics\examples\phase2_local_deterministic\data\hgac_harris_county.gpkg")
    hcad_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\hcad_harris_county.gpkg")
    gdb_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\Harvey_Depths_3m_Final.gdb")
    dem_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\Unsafe-Analytics\examples\phase2_local_deterministic\data\houston_dem.vrt")
    harris_tif_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\harvey_grid_harris_converted.tif")
    
    # 2. Load and dissolve neighborhoods boundary
    print(f"Loading neighborhoods shapefile from: {nb_path}")
    gdf_nb = gpd.read_file(nb_path)
    # Dissolve to a single MultiPolygon boundary
    nb_poly_geom = gdf_nb.geometry.unary_union
    nb_gdf_dissolved = gpd.GeoDataFrame(geometry=[nb_poly_geom], crs=gdf_nb.crs)
    print(f"Neighborhoods boundary dissolved. CRS: {gdf_nb.crs}")
    
    # 3. Clip NSI File
    print("\n[Step 1] Clipping NSI GeoJSON dataset...")
    nsi_out_1 = out_dir / "nsi_houston.geojson"
    nsi_out_2 = out_dir / "nsi_harris_county.geojson"
    
    # Reproject neighborhood boundary to NSI CRS
    nb_poly_wgs84 = nb_gdf_dissolved.to_crs("EPSG:4326").geometry.iloc[0]
    
    print(f"Reading NSI features within boundary bbox...")
    # Read with bbox query to save memory/time
    gdf_nsi = gpd.read_file(nsi_path, bbox=nb_poly_wgs84)
    print(f"Loaded {len(gdf_nsi):,} potential NSI features. Performing exact intersection clip...")
    # Exact clip
    gdf_nsi_clipped = gdf_nsi[gdf_nsi.geometry.intersects(nb_poly_wgs84)]
    print(f"Clipping done: {len(gdf_nsi_clipped):,} features kept.")
    
    print(f"Writing clipped NSI output to: {nsi_out_1}")
    gdf_nsi_clipped.to_file(nsi_out_1, driver="GeoJSON")
    gdf_nsi_clipped.to_file(nsi_out_2, driver="GeoJSON")
    
    # 4. Clip HGAC File
    print("\n[Step 2] Clipping HGAC building inventory...")
    hgac_out = out_dir / "hgac_harris_county.gpkg"
    print(f"Reading HGAC features within boundary bbox...")
    gdf_hgac = gpd.read_file(hgac_path, bbox=nb_poly_wgs84)
    print(f"Loaded {len(gdf_hgac):,} potential HGAC features. Performing exact intersection clip...")
    gdf_hgac_clipped = gdf_hgac[gdf_hgac.geometry.intersects(nb_poly_wgs84)]
    print(f"Clipping done: {len(gdf_hgac_clipped):,} features kept.")
    print(f"Writing clipped HGAC to: {hgac_out}")
    gdf_hgac_clipped.to_file(hgac_out, driver="GPKG")
    
    # 5. Clip HCAD File
    print("\n[Step 3] Clipping HCAD parcels database...")
    hcad_out = out_dir / "hcad_harris_county.gpkg"
    print(f"Reading HCAD features...")
    gdf_hcad = gpd.read_file(hcad_path)
    nb_poly_hcad = nb_gdf_dissolved.to_crs(gdf_hcad.crs).geometry.iloc[0]
    print(f"Performing exact intersection clip...")
    gdf_hcad_clipped = gdf_hcad[gdf_hcad.geometry.intersects(nb_poly_hcad)]
    print(f"Clipping done: {len(gdf_hcad_clipped):,} features kept.")
    print(f"Writing clipped HCAD to: {hcad_out}")
    gdf_hcad_clipped.to_file(hcad_out, driver="GPKG")
    
    # 6. Clip Depth GDB Raster
    print("\n[Step 4] Clipping Harvey Depth GDB Raster layer...")
    depth_out = out_dir / "Harvey_Depths_3m_v3.tif"
    conn_str = f"OpenFileGDB:{gdb_path}:Harvey_Depths_3m_v3"
    
    try:
        with rasterio.open(conn_str) as src:
            # Reproject neighborhood boundary to raster CRS
            nb_poly_raster = nb_gdf_dissolved.to_crs(src.crs).geometry.values
            print(f"Raster CRS: {src.crs}. Bounding box crop in progress...")
            out_image, out_transform = rasterio.mask.mask(src, nb_poly_raster, crop=True)
            
            # Prepare metadata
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
            
    # 8. Clip Harris TIFF Raster
    print("\n[Step 6] Clipping Harvey Harris converted TIFF raster...")
    harris_out = out_dir / "harvey_grid_harris_converted.tif"
    
    try:
        with rasterio.open(str(harris_tif_path)) as src:
            nb_poly_harris = nb_gdf_dissolved.to_crs(src.crs).geometry.values
            print(f"Harris TIFF CRS: {src.crs}. Bounding box crop in progress...")
            out_image, out_transform = rasterio.mask.mask(src, nb_poly_harris, crop=True)
            
            out_meta = src.meta.copy()
            out_meta.update({
                "driver": "GTiff",
                "height": out_image.shape[1],
                "width": out_image.shape[2],
                "transform": out_transform
            })
            print(f"Writing clipped Harris GeoTIFF to: {harris_out}")
            with rasterio.open(harris_out, "w", **out_meta) as dest:
                dest.write(out_image)
    except Exception as e:
        print(f"[Warning] Failed to clip Harris GeoTIFF raster: {e}")
            
    print("\n" + "=" * 65)
    print(" CLIPPING COMPLETE! ALL OUTPUTS SAVED IN database/houston_data")
    print("=" * 65)

if __name__ == "__main__":
    main()

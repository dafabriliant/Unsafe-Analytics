import sys
from pathlib import Path
import geopandas as gpd
import pandas as pd
import pyogrio

def main():
    root = Path(__file__).resolve().parents[1]
    data_dir = root / "data"
    
    parcel_path = data_dir / "Parcels_2025_Oct" / "Parcels_2025_Oct" / "Parcels.shp"
    building_path = data_dir / "Real_building_land" / "building_res.txt"
    output_path = data_dir / "hgac_harris_county.gpkg"
    
    print(f"Source Parcel Shapefile: {parcel_path}")
    print(f"Source Building file:   {building_path}")
    print(f"Target GeoPackage:      {output_path}")
    
    if not parcel_path.exists():
        print(f"Error: Parcel Shapefile not found at {parcel_path}")
        sys.exit(1)
        
    if not building_path.exists():
        print(f"Error: Building text file not found at {building_path}")
        sys.exit(1)
        
    # 1. Load parcel attributes without geometry first (using columns=['HCAD_NUM'])
    print("Reading parcel account numbers (no geometries)...")
    df_parcels = pyogrio.read_dataframe(parcel_path, read_geometry=False, columns=['HCAD_NUM'])
    df_parcels['HCAD_NUM'] = df_parcels['HCAD_NUM'].astype(str).str.strip()
    df_parcels['fid'] = df_parcels.index
    
    # 2. Read building records (only residential building_res.txt)
    print("Reading residential building records...")
    df_bldg = pd.read_csv(
        building_path, 
        sep='\t', 
        usecols=['acct', 'property_use_cd', 'bld_num', 'cama_replacement_cost'],
        dtype={'acct': str, 'property_use_cd': str, 'bld_num': float},
        low_memory=False, 
        encoding='latin1'
    )
    df_bldg['acct'] = df_bldg['acct'].astype(str).str.strip()
    df_bldg['bld_num'] = df_bldg['bld_num'].fillna(1).astype(int)
    
    # 3. Merge attributes to identify matching fids
    print("Matching building accounts with parcel records...")
    df_merged = df_parcels.merge(df_bldg, left_on='HCAD_NUM', right_on='acct', how='inner')
    matched_fids = df_merged['fid'].unique()
    print(f"Found {len(matched_fids):,} matching parcel FIDs out of {len(df_parcels):,} total parcels.")
    
    # 4. Read the geometries ONLY for the matched FIDs to save memory and time
    print("Reading geometries of matched parcels...")
    gdf_parcels_geom = pyogrio.read_dataframe(parcel_path, columns=[], fids=matched_fids)
    gdf_parcels_geom['fid'] = gdf_parcels_geom.index
    
    # 5. Merge geometries with attributes
    print("Assembling final residential dataset...")
    gdf_final = gdf_parcels_geom.merge(df_merged, on='fid', how='inner')
    gdf_final = gpd.GeoDataFrame(gdf_final, geometry='geometry', crs=gdf_parcels_geom.crs)
    
    # 6. Reproject to WGS84 (EPSG:4326) as expected by the pipeline config
    print("Reprojecting geometries to EPSG:4326...")
    gdf_final = gdf_final.to_crs("EPSG:4326")
    
    # Map property_use_cd to standardized land_use categories
    hcad_lu_map = {
        'A1': 'SFR', 'A2': 'SFR', 'A3': 'SFR', 'A4': 'SFR', 'E1': 'SFR', 'Z2': 'SFR', 'Z3': 'SFR', 'Z4': 'SFR',
        'B1': 'MFR', 'B2': 'MFR', 'B3': 'MFR', 'B4': 'MFR', 'Z1': 'MFR',
        'Z5': 'HRR'
    }
    mapped_land_use = gdf_final['property_use_cd'].astype(str).str.strip().map(hcad_lu_map).fillna('SFR')
    
    # Form the standardized columns schema expected by load_hgac / damage engine
    schema = {
        'bldg_id': gdf_final['HCAD_NUM'],
        'land_use': mapped_land_use,
        'stories': 1,               # Defaulting to 1 story since we don't have fixtures.txt
        'foundation': 'Slab on Grade', # Defaulting to Slab on Grade
        'structure_val': pd.to_numeric(gdf_final['cama_replacement_cost'], errors='coerce').fillna(0.0).astype(float),
        'found_ht': 1.0,            # Standard foundation height for Slab on Grade in feet
        'geometry': gdf_final['geometry']
    }
    
    res_gdf = gpd.GeoDataFrame(schema, crs="EPSG:4326")
    
    # Filter out invalid or empty geometries
    valid_mask = res_gdf.geometry.notna() & (~res_gdf.geometry.is_empty)
    res_gdf = res_gdf.loc[valid_mask]
    
    # 7. Write to GPKG
    if output_path.exists():
        print(f"Removing existing file at {output_path}...")
        output_path.unlink()
        
    print(f"Writing {len(res_gdf):,} residential structures to GeoPackage...")
    res_gdf.to_file(output_path, layer="parcels", driver="GPKG", engine="pyogrio")
    print("Residential GeoPackage creation completed successfully!")

if __name__ == "__main__":
    main()

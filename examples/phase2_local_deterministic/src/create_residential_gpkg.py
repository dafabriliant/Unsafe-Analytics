import sys
from pathlib import Path
import geopandas as gpd
import pandas as pd
import numpy as np
import pyogrio

def main():
    phase2_root = Path(__file__).resolve().parents[1]
    phase1_data = Path(__file__).resolve().parents[2] / "phase1_deterministic" / "data"
    
    parcel_path = phase1_data / "Parcels_2025_Oct" / "Parcels_2025_Oct" / "Parcels.shp"
    building_path = phase1_data / "Real_building_land" / "building_res.txt"
    output_path = phase2_root / "data" / "hgac_harris_county.gpkg"
    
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
        usecols=['acct', 'property_use_cd', 'bld_num', 'cama_replacement_cost', 'heat_ar', 'base_ar'],
        dtype={'acct': str, 'property_use_cd': str, 'bld_num': float, 'heat_ar': float, 'base_ar': float},
        low_memory=False, 
        encoding='latin1'
    )
    df_bldg['acct'] = df_bldg['acct'].astype(str).str.strip()
    df_bldg['bld_num'] = df_bldg['bld_num'].fillna(1).astype(int)
    
    # Map property_use_cd to standardized land_use categories
    hcad_lu_map = {
        'A1': 'SFR', 'A2': 'SFR', 'A3': 'SFR', 'A4': 'SFR', 'E1': 'SFR', 'Z2': 'SFR', 'Z3': 'SFR', 'Z4': 'SFR'
    }
    
    # Filter buildings to keep only SFR (Single-Family Residential) as requested
    df_bldg['land_use'] = df_bldg['property_use_cd'].astype(str).str.strip().map(hcad_lu_map)
    df_bldg = df_bldg[df_bldg['land_use'] == 'SFR'].copy()
    
    # Create a unique building ID by combining account number and building number
    df_bldg['unique_bldg_id'] = df_bldg['acct'] + '_' + df_bldg['bld_num'].astype(str)
    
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
    
    # Determine stories dynamically based on the ratio of heated area to base area
    print("Varying building stories based on heated/base area ratio...")
    base_ar = gdf_final['base_ar'].fillna(0.0)
    heat_ar = gdf_final['heat_ar'].fillna(0.0)
    # If heated area is > 1.2x the base first floor area, class it as a 2-story structure
    ratio = np.where(base_ar > 0, heat_ar / base_ar, 1.0)
    stories = np.where(ratio > 1.2, 2, 1)
    
    # Assign foundations randomly with a fixed seed to get realistic proportions (Slab, Crawlspace, Basement)
    print("Varying foundation types randomly (85% Slab, 10% Crawlspace, 5% Basement)...")
    np.random.seed(42)
    fnd_choices = ['Slab on Grade', 'Crawlspace', 'Basement']
    fnd_probs = [0.85, 0.10, 0.05]
    fnd_draws = np.random.choice(fnd_choices, size=len(gdf_final), p=fnd_probs)
    
    # FFE height mapping based on foundation type
    fnd_ht_map = {
        'Slab on Grade': 1.0,
        'Crawlspace': 2.0,
        'Basement': 4.0
    }
    found_ht = pd.Series(fnd_draws).map(fnd_ht_map).values
    
    # Form the standardized columns schema expected by load_hgac / damage engine
    schema = {
        'bldg_id': gdf_final['unique_bldg_id'],
        'land_use': gdf_final['land_use'],
        'stories': stories,
        'foundation': fnd_draws,
        'structure_val': pd.to_numeric(gdf_final['cama_replacement_cost'], errors='coerce').fillna(0.0).astype(float),
        'found_ht': found_ht,
        'geometry': gdf_final['geometry']
    }
    
    res_gdf = gpd.GeoDataFrame(schema, crs="EPSG:4326")
    
    # Filter out invalid or empty geometries
    valid_mask = res_gdf.geometry.notna() & (~res_gdf.geometry.is_empty)
    res_gdf = res_gdf.loc[valid_mask].copy()
    
    # Deduplicate by bldg_id to guarantee unique index for Phase 3
    print("Deduplicating structures by unique building ID...")
    res_gdf.drop_duplicates(subset=['bldg_id'], inplace=True)
    
    # 7. Write to GPKG
    if output_path.exists():
        print(f"Removing existing file at {output_path}...")
        output_path.unlink()
        
    print(f"Writing {len(res_gdf):,} residential structures to GeoPackage...")
    res_gdf.to_file(output_path, layer="parcels", driver="GPKG", engine="pyogrio")
    print("Residential GeoPackage creation completed successfully!")

if __name__ == "__main__":
    main()

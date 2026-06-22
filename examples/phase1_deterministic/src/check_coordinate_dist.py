import geopandas as gpd
from pathlib import Path
from shapely.ops import nearest_points

def check_distance():
    nsi_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/outputs/damage_per_structure.gpkg")
    hgac_path = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase2_local_deterministic/outputs/damage_per_structure_local.gpkg")
    
    if not nsi_path.exists() or not hgac_path.exists():
        print("Required geopackages do not exist.")
        return
        
    print("Reading NSI and HGAC datasets...")
    nsi = gpd.read_file(nsi_path).to_crs("EPSG:32615")
    hgac = gpd.read_file(hgac_path).to_crs("EPSG:32615")
    
    target_ids = [489360221, 489360250, 489360253, 489360254, 489360262]
    nsi['fd_id_str'] = nsi['fd_id'].astype(str)
    target_ids_str = [str(x) for x in target_ids]
    
    matched = nsi[nsi['fd_id_str'].isin(target_ids_str)]
    
    # Union all HGAC geometries to find the nearest point
    hgac_union = hgac.unary_union
    
    print("\nDistance to closest HGAC building centroid:")
    for _, row in matched.iterrows():
        geom = row.geometry
        nearest_geom = nearest_points(geom, hgac_union)[1]
        dist_ft = geom.distance(nearest_geom) * 3.28084  # convert UTM meters to feet
        print(f"NSI ID: {row['fd_id']} | Depth: {row['depth_raw']:.2f} ft | Dist to nearest HGAC building: {dist_ft:.2f} feet")

if __name__ == "__main__":
    check_distance()

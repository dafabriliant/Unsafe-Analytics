import geopandas as gpd
import pandas as pd
from pathlib import Path
import report_pdf
import sys

def test():
    # Load a small sample of the damaged data to run generate_charts
    out_dir = Path("../outputs")
    gpkg_path = out_dir / "damage_per_structure.gpkg"
    
    if not gpkg_path.exists():
        print(f"Error: {gpkg_path} does not exist. Run run_phase1.py first.")
        return
        
    print(f"Reading sample structures from {gpkg_path}...")
    try:
        damaged = gpd.read_file(gpkg_path, rows=100)
    except Exception as e:
        print(f"Failed to read geopackage: {e}")
        return
        
    flags_summary = pd.DataFrame([
        {"check": "Missing/suspicious found_ht", "n_flagged": 0, "pct": 0.0},
        {"check": "Residential/commercial conflict", "n_flagged": 0, "pct": 0.0},
        {"check": "Null/low val_struct", "n_flagged": 0, "pct": 0.0},
        {"check": "Unsupported foundation (pier/pile)", "n_flagged": 0, "pct": 0.0},
        {"check": "ANY flag", "n_flagged": 0, "pct": 0.0}
    ])
    
    temp_dir = Path("temp_test_charts")
    temp_dir.mkdir(exist_ok=True)
    
    print("Running generate_charts...")
    # Modify generate_charts to raise errors directly instead of catching them,
    # or print them explicitly. Let's trace it.
    try:
        chart_paths = report_pdf.generate_charts(damaged, flags_summary, temp_dir)
        print("Generated chart paths:", chart_paths)
    except Exception as e:
        print("Exception in generate_charts:", e)

if __name__ == "__main__":
    test()

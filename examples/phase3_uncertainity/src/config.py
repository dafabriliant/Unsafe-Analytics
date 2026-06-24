"""
config.py
=========
Central configuration for Phase 3 (Full UNSAFE with Uncertainty Propagation)
using the local HGAC building inventory.
"""

from dataclasses import dataclass, field
from pathlib import Path
import yaml

# --------------------------------------------------------------------------
# Paths Resolver
# --------------------------------------------------------------------------
@dataclass
class Paths:
    """Resolve all input/output paths relative to the Phase 3 workspace root."""
    # This file is under examples/phas3_uncertainity/src/config.py, so parent of parent is phas3_uncertainity root
    root: Path = Path(__file__).resolve().parents[1]
    
    # Input files and directories (reused from Phase 2 to avoid duplicate data files)
    phase2_data_dir: Path = field(init=False)
    hgac_file: Path = field(init=False)
    depth_raster: Path = field(init=False)
    
    # Output and interim directories inside Phase 3
    data_dir: Path = field(init=False)
    vuln_dir_uz: Path = field(init=False)
    vuln_dir_i: Path = field(init=False)
    results_dir: Path = field(init=False)
    outputs_dir: Path = field(init=False)
    
    # Specific output files
    base_df_pqt: Path = field(init=False)
    ensemble_pqt: Path = field(init=False)
    summary_report: Path = field(init=False)

    def __post_init__(self):
        self.phase2_data_dir = self.root.parent / "phase2_local_deterministic" / "data"
        
        bray_hgac = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/BRAY_BAYOU_DATA/hgac_harris_county.gpkg")
        houston_hgac = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/houston_data/hgac_harris_county.gpkg")
        
        if bray_hgac.exists():
            self.hgac_file = bray_hgac
        elif houston_hgac.exists():
            self.hgac_file = houston_hgac
        else:
            self.hgac_file = self.phase2_data_dir / "hgac_harris_county.gpkg"
            
        custom_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
        if custom_gdb.exists():
            self.depth_raster = custom_gdb
        else:
            self.depth_raster = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/Harvey_Depths_3m_Final.gdb")
            
        self.data_dir = self.root / "data"
        self.vuln_dir_uz = self.phase2_data_dir
        self.vuln_dir_i = self.data_dir / "interim" / "vuln"
        self.results_dir = self.data_dir / "results"
        self.outputs_dir = self.root / "outputs"
        
        self.base_df_pqt = self.results_dir / "base_df.pqt"
        self.ensemble_pqt = self.results_dir / "ensemble.pqt"
        self.summary_report = self.outputs_dir / "phase3_summary.md"
        
        # Ensure output directories exist
        self.results_dir.mkdir(parents=True, exist_ok=True)
        self.outputs_dir.mkdir(parents=True, exist_ok=True)
        self.vuln_dir_i.mkdir(parents=True, exist_ok=True)

    def set_suffix(self, suffix: str):
        self.base_df_pqt = self.results_dir / f"base_df_{suffix}.pqt"
        self.ensemble_pqt = self.results_dir / f"ensemble_{suffix}.pqt"
        self.summary_report = self.outputs_dir / f"phase3_summary_{suffix}.md"

# Path singleton
PATHS = Paths()

# --------------------------------------------------------------------------
# Load config.yaml Configuration
# --------------------------------------------------------------------------
config_path = PATHS.root / "config.yaml"
with open(config_path, "r") as f:
    CONFIG_DATA = yaml.safe_load(f)

# Extract config variables with defaults
HGAC_CRS = CONFIG_DATA.get("hgac_crs", "EPSG:4326")
ANALYSIS_CRS = CONFIG_DATA.get("analysis_crs", "EPSG:32615")
HAZ_CRS = CONFIG_DATA.get("haz_crs", "EPSG:32615")
DEPTH_RASTER_UNITS = CONFIG_DATA.get("depth_raster_units", "ft")

SOWS = CONFIG_DATA.get("sows", 1000)
COEF_VAR = CONFIG_DATA.get("coef_var", 0.2)
FFE_DICT = CONFIG_DATA.get("ffe_dict", {
    "S": [0.0, 0.5, 1.5],
    "C": [0.0, 1.5, 4.0],
    "B": [0.0, 1.5, 4.0]
})
DDFS = CONFIG_DATA.get("ddfs", ["hazus", "naccs"])
RPS = CONFIG_DATA.get("RPs", ["0_2", "01", "02", "10"])

custom_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
if custom_gdb.exists():
    HAZ_FILENAME = "Depth_{rp}pct"
else:
    HAZ_FILENAME = CONFIG_DATA.get("haz_filename", "Depth_{rp}pct")

MTR_TO_FT = 3.28084

# --------------------------------------------------------------------------
# Data-health-check thresholds (reused from Phase 2)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class HealthThresholds:
    stories_min: int = 1
    stories_suspicious_high: int = 40
    val_struct_critical: float = 1_000.0       # at/below this -> unusable record
    val_struct_suspicious_low: float = 20_000.0 # below this -> flag/notify
    found_ht_min: float = 0.0                  # in feet
    found_ht_suspicious_high: float = 20.0     # in feet

THRESHOLDS = HealthThresholds()

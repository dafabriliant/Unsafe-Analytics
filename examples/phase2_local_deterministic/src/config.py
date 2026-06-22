"""
config.py
=========
Central configuration for the Phase 2 deterministic flood-damage pipeline
using the HGAC local building inventory (Harris County / Houston, TX).

References
----------
- HGAC inventory layout: Houston-Galveston Area Council GIS databases
- Projection: analysis in UTM Zone 15N (EPSG:32615), native data in WGS84 (EPSG:4326)
"""

from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Coordinate reference systems
# --------------------------------------------------------------------------
# HGAC input CRS. Our synthetic is EPSG:4326, but the actual file could be different.
# If your shapefile is projected in state plane, edit this to match.
HGAC_CRS = "EPSG:4326"
# Analysis / output CRS for Harris County: UTM Zone 15N (metres).
ANALYSIS_CRS = "EPSG:32615"

# --------------------------------------------------------------------------
# Unit conventions
# --------------------------------------------------------------------------
# US depth-damage functions are defined in FEET.
# The Hurricane Harvey depth grid is in FEET (for the FileGDB grid layer).
MTR_TO_FT = 3.28084
DEPTH_RASTER_UNITS = "ft"          # "m" or "ft"

# --------------------------------------------------------------------------
# HGAC Category Mappings & Mapped Curves
# --------------------------------------------------------------------------
# List of valid land use categories we map:
# SFR: Single Family Residential
# MFR: Multi-Family Residential (Apartments/Townhomes)
# COM: Commercial / Office
# HRR: High-Rise Residential
# IND: Industrial
# VAC: Vacant (non-structural)
VALID_LAND_USES = ("SFR", "MFR", "COM", "HRR", "IND", "VAC")

# --------------------------------------------------------------------------
# Data-health-check thresholds
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class HealthThresholds:
    # stories (building floors)
    stories_min: int = 1
    stories_suspicious_high: int = 40
    # structure_val, in USD
    val_struct_critical: float = 1_000.0     # at/below this -> unusable record
    val_struct_suspicious_low: float = 20_000.0  # below this -> flag (Houston median ~$276k)

# --------------------------------------------------------------------------
# Pipeline paths
# --------------------------------------------------------------------------
@dataclass
class Paths:
    """Resolve all input/output paths relative to a project root."""
    root: Path = Path(__file__).resolve().parents[1]
    hgac_file: Path = field(init=False)        # input HGAC gpkg
    depth_raster: Path = field(init=False)     # input Harvey depth grid (.tif)
    out_dir: Path = field(init=False)
    out_gpkg: Path = field(init=False)         # per-structure damage (spatial)
    out_summary: Path = field(init=False)      # text/markdown summary report
    out_pdf: Path = field(init=False)          # PDF summary report with charts
    out_flags: Path = field(init=False)        # flagged records from health check

    def __post_init__(self):
        bray_hgac = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/BRAY_BAYOU_DATA/hgac_harris_county.gpkg")
        houston_hgac = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/houston_data/hgac_harris_county.gpkg")
        
        if bray_hgac.exists():
            self.hgac_file = bray_hgac
        elif houston_hgac.exists():
            self.hgac_file = houston_hgac
        else:
            self.hgac_file = self.root / "data" / "hgac_harris_county.gpkg"
            
        custom_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
        if custom_gdb.exists():
            self.depth_raster = "OpenFileGDB:" + str(custom_gdb) + ":Depth_01pct"
        else:
            phase1_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/Harvey_Depths_3m_Final.gdb")
            self.depth_raster = "OpenFileGDB:" + str(phase1_gdb) + ":Harvey_Depths_3m_v3"
            
        self.out_dir = self.root / "outputs"
        self.out_gpkg = self.out_dir / "damage_per_structure_local.gpkg"
        self.out_summary = self.out_dir / "phase2_summary.md"
        self.out_pdf = self.out_dir / "phase2_summary_report.pdf"
        self.out_flags = self.out_dir / "hgac_health_check_flags.csv"
        self.out_dir.mkdir(parents=True, exist_ok=True)

# Singletons other modules import
THRESHOLDS = HealthThresholds()
PATHS = Paths()

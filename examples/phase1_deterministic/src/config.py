"""
config.py
=========
Central configuration for the Phase 1 deterministic flood-damage pipeline
(Harris County / Houston, TX).

Everything that a user might want to tune — file paths, coordinate reference
systems, unit conventions, and data-quality thresholds — lives here so the
rest of the code never hard-codes "magic numbers".

References
----------
- CRS convention: Doss-Gollin lab (ingest WGS84 -> analyse in UTM 15N)
- NSI columns / units: USACE NSI Technical Documentation (2024)
- Foundation-type scope (B/C/S): Pollack et al. (2025) UNSAFE v0.1 docs
"""

from dataclasses import dataclass, field
from pathlib import Path

# --------------------------------------------------------------------------
# Coordinate reference systems
# --------------------------------------------------------------------------
# NSI is always delivered in geographic WGS84.
NSI_CRS = "EPSG:4326"
# Analysis / output CRS for Harris County: UTM Zone 15N (metres).
# Always project to this before computing any area/distance.
ANALYSIS_CRS = "EPSG:32615"

# --------------------------------------------------------------------------
# Unit conventions  (THE most important block in this file)
# --------------------------------------------------------------------------
# US depth-damage functions are defined in FEET.
# The Hurricane Harvey depth grid is in METRES (NAVD88).
# We therefore sample the raster in its native metres, and convert to feet
# EXACTLY ONCE, inside the damage engine. Do not pre-convert anywhere else.
MTR_TO_FT = 3.28084
# Set the units your depth raster is stored in. Harvey PRIMo grid = "m".
DEPTH_RASTER_UNITS = "ft"          # "m" or "ft"

# --------------------------------------------------------------------------
# Scope filters (Phase 1 = residential, supported foundations only)
# --------------------------------------------------------------------------
# NSI 'st_damcat' value that marks a residential structure.
RESIDENTIAL_DAMCAT = "RES"
# occtype prefix that marks single-family residential.
RESIDENTIAL_OCC_PREFIX = "RES1"
# Foundation types that have damage functions in UNSAFE (Basement/Crawl/Slab).
# Pier ('P') and pile ('I'/'L') are NOT supported and are flagged, not silently
# dropped (cf. ensemble.py, which drops them without warning).
SUPPORTED_FOUNDATIONS = ("B", "C", "S")

# --------------------------------------------------------------------------
# Data-health-check thresholds
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class HealthThresholds:
    # found_ht (foundation height / first-floor elevation), in FEET
    found_ht_min: float = 0.0          # below this is physically suspicious
    found_ht_suspicious_high: float = 20.0   # above this is almost certainly an error
    # val_struct (structure replacement value), in USD
    val_struct_critical: float = 1_000.0     # at/below this -> unusable record
    val_struct_suspicious_low: float = 20_000.0  # below this -> flag (Houston median ~$276k)


# --------------------------------------------------------------------------
# Pipeline paths
# --------------------------------------------------------------------------
@dataclass
class Paths:
    """Resolve all input/output paths relative to a project root."""
    root: Path = Path(__file__).resolve().parents[1]
    nsi_file: Path = field(init=False)         # input NSI (geojson or csv)
    depth_raster: Path = field(init=False)     # input Harvey depth grid (.tif)
    out_dir: Path = field(init=False)
    out_gpkg: Path = field(init=False)         # per-structure damage (spatial)
    out_summary: Path = field(init=False)      # text/markdown summary report
    out_pdf: Path = field(init=False)          # PDF summary report with charts
    out_flags: Path = field(init=False)        # flagged records from health check

    def __post_init__(self):
        bray_nsi = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/BRAY_BAYOU_DATA/nsi_houston.geojson")
        houston_nsi = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/houston_data/nsi_houston.geojson")
        
        if bray_nsi.exists():
            self.nsi_file = bray_nsi
        elif houston_nsi.exists():
            self.nsi_file = houston_nsi
        else:
            self.nsi_file = self.root / "data" / "nsi_houston.geojson"
            
        # Default to the user's requested houston_grid_harris.gdb depth grid
        custom_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/Unsafe-Analytics/examples/phase1_deterministic/houston_grid_harris.gdb")
        if custom_gdb.exists():
            self.depth_raster = "OpenFileGDB:" + str(custom_gdb) + ":Depth_01pct"
        else:
            new_gdb = Path("d:/Kuliahhh/SEMSTER 6/GIS/database/Harvey_Depths_3m_Final.gdb")
            self.depth_raster = "OpenFileGDB:" + str(new_gdb) + ":Harvey_Depths_3m_v3"
            
        self.out_dir = self.root / "outputs"
        self.out_gpkg = self.out_dir / "damage_per_structure.gpkg"
        self.out_summary = self.out_dir / "phase1_summary.md"
        self.out_pdf = self.out_dir / "phase1_summary_report.pdf"
        self.out_flags = self.out_dir / "nsi_health_check_flags.csv"
        self.out_dir.mkdir(parents=True, exist_ok=True)


# Singletons other modules import.
THRESHOLDS = HealthThresholds()
PATHS = Paths()

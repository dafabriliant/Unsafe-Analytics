"""
ddf.py
======
Depth-damage functions (DDFs) loaded from OFFICIAL source tables.

Phase 1 uses the **NACCS "Most Likely"** (ML) curves — the deterministic
central estimate from the USACE North Atlantic Coast Comprehensive Study.
These are the same curves UNSAFE's `benchmark_naccs_loss` uses (the [1]
index of the triangular params = "mode" = ML).

The HAZUS curves (from `haz_fl_dept.csv`) are also loadable here for
comparison, routed through `riverine_ids.csv` to pick the correct
DmgFnId per archetype.

Matching logic (mirrors UNSAFE's ensemble.py archetype construction):
    story_code = "1S" if num_story == 1 else "2S"
    base_code  = "WB" if found_type == "B" else "NB"
    ddf_key    = story_code + base_code   # e.g. "1SNB"

References
----------
- NACCS DDFs: USACE North Atlantic Coast Comprehensive Study (2015)
- HAZUS DDFs: FEMA Hazus Flood Model Technical Manual, Ch. 5
- Archetype logic: Pollack et al. (2025) UNSAFE ensemble.py
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

# --------------------------------------------------------------------------
# Parse NACCS depth column headers into numeric feet.
#   "ft09m" -> -9.0,  "ft0.5m" -> -0.5,  "ft0" -> 0.0,
#   "ft0.5" -> +0.5,  "ft10" -> +10.0
# --------------------------------------------------------------------------
def _parse_naccs_depth_col(col: str) -> float:
    """Convert a NACCS column header like 'ft09m' or 'ft0.5' to a float (feet)."""
    s = col.replace("ft", "")
    if s.endswith("m"):                # negative (minus) depths
        return -float(s[:-1])
    return float(s)


def _load_naccs_curves(csv_path: str | Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """
    Load NACCS DDFs from the official CSV and return ML (Most Likely) curves.

    Returns
    -------
    dict : ddf_key -> (depth_ft_array, damage_fraction_array)
        e.g. "1SNB" -> (array([-9, -8, ..., 10]), array([0, 0, ..., 0.65]))
    """
    df = pd.read_csv(csv_path, encoding="utf-8-sig")

    # Only keep "ML" (Most Likely) rows for Phase 1 deterministic.
    ml = df[df["DamageCategory"] == "ML"].copy()

    # Identify depth columns (everything starting with "ft").
    depth_cols = [c for c in df.columns if c.startswith("ft")]
    depth_ft = np.array([_parse_naccs_depth_col(c) for c in depth_cols])

    # Sort by ascending depth (the CSV columns aren't guaranteed in order).
    sort_idx = np.argsort(depth_ft)
    depth_ft = depth_ft[sort_idx]

    curves = {}
    for _, row in ml.iterrows():
        occ = row["Occupancy"]              # e.g. "RES1-1SNB"
        if occ.startswith("RES1-"):
            key = occ.replace("RES1-", "")
        elif occ.startswith("RES3A-"):
            key = occ.replace("RES", "")
        elif occ.startswith("COM-"):
            key = occ.replace("COM-", "")
        elif occ.startswith("RES-"):
            key = occ.replace("RES-", "")
        else:
            key = occ
        # Damage values as fraction (CSV is in percent 0-100 -> divide by 100).
        vals = row[depth_cols].to_numpy(dtype=float)[sort_idx] / 100.0
        curves[key] = (depth_ft.copy(), vals)
    return curves


# --------------------------------------------------------------------------
# Module-level curve library — loaded lazily on first call.
# --------------------------------------------------------------------------
_CURVES: dict[str, tuple[np.ndarray, np.ndarray]] | None = None
_CSV_PATH: Path = Path(__file__).resolve().parents[1] / "data" / "naccs_ddfs.csv"
DEFAULT_DDF_KEY = "1SNB"


def _get_curves() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    global _CURVES
    if _CURVES is None:
        _CURVES = _load_naccs_curves(_CSV_PATH)
        print(f"[ddf] loaded {len(_CURVES)} NACCS ML curves: {sorted(_CURVES.keys())}")
    return _CURVES


# Keep the public name so the rest of the pipeline doesn't change.
@property
def DDF_CURVES():
    return _get_curves()


# --------------------------------------------------------------------------
# Hazus curves loading and parsing
# --------------------------------------------------------------------------
_HAZUS_CURVES: dict[str, tuple[np.ndarray, np.ndarray]] | None = None
_HAZUS_CSV_PATH: Path = Path(__file__).resolve().parents[1] / "data" / "haz_fl_dept.csv"


def _parse_hazus_depth_col(col: str) -> float:
    """Parse Hazus depth column format (e.g. 'ft04m' to -4.0, 'ft12_5' to 12.5)."""
    s = col.replace("ft", "")
    is_neg = False
    if s.endswith("m"):
        is_neg = True
        s = s[:-1]
    s = s.replace("_", ".")
    val = float(s)
    return -val if is_neg else val


def _load_hazus_curves(csv_path: Path) -> dict[str, tuple[np.ndarray, np.ndarray]]:
    """
    Load Hazus curves from the official CSV and map them to archetypes.
    
    Hazus IDs used:
      - '1SNB' -> 105 (one floor, no basement, Structure, A-Zone)
      - '1SWB' -> 106 (one floor, w/ basement, Structure, A-Zone)
      - '2SNB' -> 107 (two floors, no basement, Structure, A-Zone)
      - '2SWB' -> 108 (two floors, w/ basement, Structure, A-Zone)
    """
    df = pd.read_csv(csv_path, encoding="utf-8-sig")
    
    key_to_id = {
        "1SNB": 105,
        "1SWB": 106,
        "2SNB": 107,
        "2SWB": 108
    }
    
    depth_cols = [c for c in df.columns if c.startswith("ft")]
    
    curves = {}
    for key, dmg_fn_id in key_to_id.items():
        row_mask = df["DmgFnId"] == dmg_fn_id
        if not row_mask.any():
            raise ValueError(f"Hazus DmgFnId {dmg_fn_id} for {key} not found in {csv_path}")
        
        # Filter for building structure rows
        sub = df[row_mask]
        if "Cover_Class" in sub.columns:
            sub = sub[sub["Cover_Class"].astype(str).str.lower().str.startswith("bldg")]
        if sub.empty:
            sub = df[row_mask]
        
        row = sub.iloc[0]
        
        valid_cols = []
        depth_vals = []
        for col in depth_cols:
            val = row[col]
            if pd.isna(val) or val == "NA" or str(val).strip() == "" or str(val).strip() == "nan":
                continue
            try:
                float(val)
                valid_cols.append(col)
                depth_vals.append(_parse_hazus_depth_col(col))
            except ValueError:
                continue
        
        depth_ft = np.array(depth_vals)
        sort_idx = np.argsort(depth_ft)
        depth_ft = depth_ft[sort_idx]
        vals = row[valid_cols].to_numpy(dtype=float)[sort_idx] / 100.0
        curves[key] = (depth_ft.copy(), vals)
        
    return curves


def _get_hazus_curves() -> dict[str, tuple[np.ndarray, np.ndarray]]:
    global _HAZUS_CURVES
    if _HAZUS_CURVES is None:
        _HAZUS_CURVES = _load_hazus_curves(_HAZUS_CSV_PATH)
        print(f"[ddf] loaded {len(_HAZUS_CURVES)} Hazus curves: {sorted(_HAZUS_CURVES.keys())}")
    return _HAZUS_CURVES


def interpolate_damage_hazus(inundation_ft: np.ndarray, ddf_key: str) -> np.ndarray:
    """Linearly interpolate Hazus damage fraction for a single key."""
    curves = _get_hazus_curves()
    depths, fracs = curves[ddf_key]
    return np.interp(inundation_ft, depths, fracs)


def damage_fraction_by_group_hazus(inundation_ft: pd.Series, ddf_keys: pd.Series) -> pd.Series:
    """Vectorised Hazus damage-fraction lookup across the whole inventory."""
    out = pd.Series(0.0, index=inundation_ft.index, dtype=float)
    for key in ddf_keys.unique():
        curves = _get_hazus_curves()
        lookup_key = key if key in curves else DEFAULT_DDF_KEY
        mask = ddf_keys == key
        out.loc[mask] = interpolate_damage_hazus(inundation_ft.loc[mask].to_numpy(), lookup_key)
    return out.clip(0.0, 1.0)


# --------------------------------------------------------------------------
# Matching logic (unchanged from before — mirrors UNSAFE's ensemble.py).
# --------------------------------------------------------------------------
def assign_ddf_key(num_story: pd.Series, found_type: pd.Series) -> pd.Series:
    """
    Map structure characteristics to a DDF key (vectorised).

    Parameters
    ----------
    num_story : pd.Series of int
        Number of stories (1, 2, 3, ...). 3+ is treated as "2S".
    found_type : pd.Series of str
        NSI foundation code ('B', 'C', 'S', 'P', ...). 'B' -> with-basement.

    Returns
    -------
    pd.Series of str
        DDF keys like "1SNB", "2SWB".
    """
    curves = _get_curves()
    story = np.where(pd.to_numeric(num_story, errors="coerce").fillna(1) <= 1,
                     "1S", "2S")
    base = np.where(found_type.astype(str).str.upper().eq("B"), "WB", "NB")
    keys = pd.Series(np.char.add(story.astype(str), base.astype(str)),
                     index=num_story.index)
    keys = keys.where(keys.isin(curves), DEFAULT_DDF_KEY)
    return keys


# --------------------------------------------------------------------------
# Interpolation (unchanged — but now uses real NACCS data).
# --------------------------------------------------------------------------
def interpolate_damage(inundation_ft: np.ndarray, ddf_key: str) -> np.ndarray:
    """
    Linearly interpolate the damage fraction for a single DDF curve.

    Below the curve's minimum depth -> curve's minimum damage.
    Above the curve's maximum depth -> curve's maximum damage (caps/flattens).
    """
    curves = _get_curves()
    depths, fracs = curves[ddf_key]
    return np.interp(inundation_ft, depths, fracs)


def damage_fraction_by_group(inundation_ft: pd.Series,
                             ddf_keys: pd.Series) -> pd.Series:
    """
    Vectorised damage-fraction lookup across the whole inventory.

    Loops over the handful of distinct DDF keys (typically 4) and applies
    np.interp to each masked subset — fully vectorised at structure level.
    """
    out = pd.Series(0.0, index=inundation_ft.index, dtype=float)
    for key in ddf_keys.unique():
        mask = ddf_keys == key
        out.loc[mask] = interpolate_damage(inundation_ft.loc[mask].to_numpy(), key)
    return out.clip(0.0, 1.0)

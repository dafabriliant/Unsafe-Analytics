"""
mapping.py
==========
Vectorized mapping logic to translate HGAC local building classifications and
physical characteristics into the standard USACE/NACCS DDF keys.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import ddf as ddf_mod

DEFAULT_DDF_KEY = "1SNB"

def assign_hgac_ddf_key(land_use: pd.Series,
                         stories: pd.Series,
                         foundation: pd.Series,
                         structure_val: pd.Series) -> pd.Series:
    """
    Map HGAC local inventory variables to standard DDF keys (vectorised).

    Parameters
    ----------
    land_use : pd.Series of str
        HGAC land use category (e.g. 'SFR', 'MFR', 'COM', 'IND', 'HRR').
    stories : pd.Series of int/float
        Number of building stories.
    foundation : pd.Series of str
        Local foundation description (e.g. 'Slab on Grade', 'Basement', 'Pile').
    structure_val : pd.Series of float
        Structure replacement value.

    Returns
    -------
    pd.Series of str
        DDF keys (e.g. '1SNB', '2SNB', '3A-1SNB', 'ENG', 'PRE', 'URBH').
    """
    # Clean input series
    lu = land_use.fillna("UNKNOWN").astype(str).str.upper()
    st = pd.to_numeric(stories, errors="coerce").fillna(1).astype(int)
    fd = foundation.fillna("SLAB ON GRADE").astype(str).str.upper()
    val = pd.to_numeric(structure_val, errors="coerce").fillna(0.0).astype(float)

    # Initialize with default key
    keys = pd.Series(DEFAULT_DDF_KEY, index=land_use.index, dtype=str)

    # Determine basement code (WB = With Basement, NB = No Basement)
    is_basement = fd.str.contains("BASEMENT")
    base_code = np.where(is_basement, "WB", "NB")

    # 1) Single Family Residential (SFR) -> RES1 curves
    is_sfr = lu.eq("SFR")
    story_code = np.where(st <= 1, "1S", "2S")
    sfr_keys = pd.Series(np.char.add(story_code, base_code), index=land_use.index)
    keys = keys.where(~is_sfr, sfr_keys)

    # 2) Multi-Family Residential (MFR) -> RES3A curves
    is_mfr = lu.eq("MFR")
    mfr_keys = np.where(st <= 2, "3A-1SNB", "3A-3SNB")
    keys = keys.where(~is_mfr, mfr_keys)

    # 3) High-Rise Residential (HRR) or very high stories -> URBH (Urban High Rise)
    is_hrr = lu.eq("HRR") | (st >= 8)
    keys = keys.where(~is_hrr, "URBH")

    # 4) Commercial (COM) -> COM-ENG (ENG) or COM-PRE (PRE)
    is_com = lu.eq("COM")
    # Rule: Engineered if >= 3 stories or value > $1M, else Pre-engineered
    com_keys = np.where((st >= 3) | (val > 1_000_000.0), "ENG", "PRE")
    keys = keys.where(~is_com, com_keys)

    # 5) Industrial (IND) -> Fallback to COM-PRE (PRE)
    is_ind = lu.eq("IND")
    keys = keys.where(~is_ind, "PRE")

    # 6) Specific Foundation-driven curves: Piles (OPEN / ENC)
    # If the foundation indicates elevated/pile, override mapping (unless high rise)
    is_pile = fd.str.contains("PILE") | fd.str.contains("PIER")
    is_enclosed = fd.str.contains("ENCLOSURE") | fd.str.contains("ENCLOSED")
    pile_keys = np.where(is_enclosed, "ENC", "OPEN")
    
    # Apply pile override for residential/commercial (except high rise)
    apply_pile = is_pile & ~is_hrr
    keys = keys.where(~apply_pile, pile_keys)

    # Verify that the keys exist in the curve library
    curves = ddf_mod._get_curves()
    keys = keys.where(keys.isin(curves), DEFAULT_DDF_KEY)

    return keys

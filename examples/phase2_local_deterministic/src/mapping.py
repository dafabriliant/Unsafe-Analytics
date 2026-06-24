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

def assign_hcad_ddf_key(land_use: pd.Series,
                         stories: pd.Series,
                         foundation: pd.Series,
                         structure_val: pd.Series) -> pd.Series:
    """
    Map HCAD local inventory variables to standard single-family residential DDF keys
    (1SNB, 1SWB, 2SNB, 2SWB) to match Phase 1.

    Parameters
    ----------
    land_use : pd.Series of str
        HGAC land use category.
    stories : pd.Series of int/float
        Number of building stories.
    foundation : pd.Series of str
        Local foundation description.
    structure_val : pd.Series of float
        Structure replacement value.

    Returns
    -------
    pd.Series of str
        DDF keys (e.g. '1SNB', '1SWB', '2SNB', '2SWB').
    """
    st = pd.to_numeric(stories, errors="coerce").fillna(1).astype(int)
    fd = foundation.fillna("SLAB ON GRADE").astype(str).str.upper()

    story_code = np.where(st <= 1, "1S", "2S")
    is_basement = fd.str.contains("BASEMENT") | fd.eq("B")
    base_code = np.where(is_basement, "WB", "NB")

    keys = pd.Series(np.char.add(story_code, base_code), index=land_use.index, dtype=str)

    # Verify that the keys exist in the curve library
    curves = ddf_mod._get_curves()
    keys = keys.where(keys.isin(curves), DEFAULT_DDF_KEY)

    return keys

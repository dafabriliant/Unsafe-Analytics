"""
damage.py
=========
The uncertainty damage calculation engine for Phase 3.
Interfaces with the UNSAFE core library to generate SOW realizations and calculate losses.
"""

from __future__ import annotations

import geopandas as gpd
import pandas as pd
import numpy as np

from unsafe.ensemble import get_loss_ensemble
from unsafe.ddfs import get_eal
from config import PATHS, SOWS, COEF_VAR, FFE_DICT, DDFS

def compute_damage_ensemble(gdf: gpd.GeoDataFrame, depth_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compute damage realizations and Expected Annual Loss (EAL) across 1,000 SOWs.

    Parameters
    ----------
    gdf : GeoDataFrame
        Ingested building inventory.
    depth_df : pd.DataFrame
        Depth grid values sampled at each structure centroid.

    Returns
    -------
    pd.DataFrame
        Ensemble database with 1,000 SOW realizations per structure,
        including simulated characteristics, losses, and EAL estimates.
    """
    base_df = gdf.copy()

    # 1. Map columns to match the core UNSAFE library expectation
    # get_loss_ensemble requires: ['tract_id', 'val_struct', 'num_story', 'found_type', 'occtype']
    
    # Unique ID mapping
    if "fd_id" not in base_df.columns:
        base_df["fd_id"] = base_df["bldg_id"]
    base_df = base_df.set_index("fd_id")
    
    # val_struct -> structure value (replacement cost)
    base_df["val_struct"] = base_df["structure_val"]
    
    # num_story -> Cap stories to 1 or 2 to match available Hazus and NACCS curves
    base_df["num_story"] = np.where(base_df["stories"].fillna(1).astype(int) <= 1, 1, 2)
    
    # tract_id -> dummy FIPS code since local inventory does not contain tract IDs
    base_df["tract_id"] = "48201000000"
    
    # found_type -> Map foundation descriptions to codes: Slab (S), Crawlspace (C), Basement (B)
    fnd_map = {
        'Slab on Grade': 'S',
        'Crawlspace': 'C',
        'Basement': 'B'
    }
    base_df["found_type"] = base_df["foundation"].map(fnd_map).fillna("S")

    # occtype -> Map to standard residential occupancy class (RES1) to ensure compatibility
    # with processed Hazus and NACCS curves in the UNSAFE core library
    base_df["occtype"] = "RES1"
    
    # fz_ddf -> Default flood zone for DDF assignment (Harris County is A zone for riverine)
    base_df["fz_ddf"] = "A"

    # 2. Set up simulation configurations
    run_config = {
        "n_sow": SOWS,
        "coef_var": COEF_VAR,
        "ffe_dict": FFE_DICT,
        "struct_list": ["ffe", "val_struct"],  # vary FFE and structure value
        "ddfs": DDFS,
        "base_adj": False,
        "id_col": "fd_id"
    }

    # 3. Call the core get_loss_ensemble function
    # Note: depths_df index/id_column must match base_df's index.
    # depths_df columns must match those in depth_df (which are "500", "100", "50", "10")
    exposed_depths = depth_df[depth_df.sum(axis=1) > 0]
    if len(exposed_depths) == 0:
        print("[damage] WARNING: No structures are exposed to flooding (depth > 0). Generating zero-loss ensemble...")
        # Create zero-loss ensemble for the base_df structures
        repeated_df = base_df.loc[np.repeat(base_df.index, SOWS)].reset_index()
        
        # Add simulated characteristics
        repeated_df["ffe"] = 1.0 # default FFE
        repeated_df["ffe_el"] = repeated_df["ground_elev"] + repeated_df["ffe"]
        repeated_df["val_s"] = repeated_df["val_struct"]
        repeated_df["stories"] = repeated_df["stories"].astype(str) + "S"
        repeated_df["fnd_type"] = repeated_df["found_type"]
        repeated_df["sow_ind"] = np.arange(len(repeated_df)) % SOWS
        
        # Add zero-losses and zero-EALs
        for ddf in DDFS:
            for rp in depth_df.columns:
                repeated_df[f"{ddf}_loss_{rp}"] = 0.0
            repeated_df[f"{ddf}_eal"] = 0.0
            
        # Select and order final columns to match the standard output
        loss_cols = [f"{ddf}_loss_{rp}" for ddf in DDFS for rp in depth_df.columns]
        eal_cols = [f"{ddf}_eal" for ddf in DDFS]
        final_cols = ["fd_id"] + loss_cols + ["stories", "fnd_type", "ffe", "val_s", "sow_ind", "ground_elev", "ffe_el"] + eal_cols
        
        if "fd_id" not in repeated_df.columns:
            repeated_df["fd_id"] = repeated_df["bldg_id"]
            
        return repeated_df[final_cols].reset_index(drop=True)

    batch_size = 10000
    num_exposed = len(exposed_depths)
    print(f"[damage] Executing core loss ensemble for {num_exposed:,} exposed structures in batches of {batch_size}...")

    # Pre-calculate found_param and stories_param from base_df to save memory and ensure tract consistency
    struct_tot = base_df[base_df["found_type"].isin(["B", "C", "S"])]
    
    found_sum = struct_tot.groupby(["tract_id", "found_type"]).size()
    found_prop = found_sum / struct_tot.groupby(["tract_id"]).size()
    found_param = (
        found_prop.reset_index()
        .pivot(index="tract_id", columns="found_type", values=0)
        .fillna(0)
    )
    
    stories_sum = struct_tot.groupby(["tract_id", "num_story"]).size()
    stories_prop = stories_sum / struct_tot.groupby(["tract_id"]).size()
    stories_param = (
        stories_prop.reset_index()
        .pivot(index="tract_id", columns="num_story", values=0)
        .fillna(0)
    )
    
    # Convert base_df to a plain pandas DataFrame and drop geometry to save memory
    base_df_pd = pd.DataFrame(base_df.drop(columns="geometry", errors="ignore"))
    
    # Run in batches
    ens_chunks = []
    for i in range(0, num_exposed, batch_size):
        batch_depths = exposed_depths.iloc[i : i + batch_size]
        
        # Pass copies of pre-computed params to avoid in-place modifications across batches
        run_config["found_param"] = found_param.copy()
        run_config["stories_param"] = stories_param.copy()
        
        chunk_ens = get_loss_ensemble(
            structures_df=base_df_pd,
            depths_df=batch_depths,
            config=run_config,
            vuln_dir=PATHS.vuln_dir_i
        )
        ens_chunks.append(chunk_ens)
        
    ens_df = pd.concat(ens_chunks, ignore_index=True)

    # Map ground_elev from input building inventory to calculation ensemble and calculate absolute FFE (ffe_el)
    ground_elev_lookup = base_df["ground_elev"].to_dict()
    ens_df["ground_elev"] = ens_df["fd_id"].map(ground_elev_lookup)
    ens_df["ffe_el"] = ens_df["ground_elev"] + ens_df["ffe"]

    # 4. Integrate Expected Annual Loss (EAL) across return periods
    # get_eal expects columns of the form: loss_10, loss_50, loss_100, loss_500
    print("[damage] Integrating Expected Annual Loss (EAL) via trapezoidal rule...")
    eals = {}
    for ddf in DDFS:
        col_sub = [x for x in ens_df.columns if ddf + "_loss" in x]
        loss_sub = ens_df[col_sub].copy()
        
        # Rename columns to match what get_eal expects (e.g. loss_500, loss_100, etc.)
        loss_sub.columns = ["_".join(x.split("_")[1:]) for x in col_sub]
        
        # Extract return periods from names and sort them
        ret_per_ints = [int(x.split("_")[-1]) for x in col_sub]
        rp_list = sorted(ret_per_ints)
        
        # Calculate EAL using core library get_eal
        eals[ddf] = get_eal(loss_sub, rp_list)
        
    # Append EAL columns to ensemble dataframe
    eals_df = pd.DataFrame.from_dict(eals)
    eals_df.columns = [x + "_eal" for x in eals_df.columns]
    
    # Concat results and reset index to avoid mixed-type Arrow serialization issues
    ens_df_out = pd.concat([ens_df, eals_df], axis=1)
    ens_df_out = ens_df_out.reset_index(drop=True)
    
    return ens_df_out

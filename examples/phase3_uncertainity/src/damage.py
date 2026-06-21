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
import pyarrow as pa
import pyarrow.parquet as pq
import gc

from unsafe.ensemble import get_loss_ensemble
from unsafe.ddfs import get_eal
from config import PATHS, SOWS, COEF_VAR, FFE_DICT, DDFS

class AggregatedEnsemble:
    """Mock ensemble class that mimics a pandas DataFrame for reporting, containing pre-aggregated EAL stats."""
    def __init__(self, mean_eal: pd.DataFrame, sow_totals: pd.DataFrame):
        self.mean_eal = mean_eal
        self.sow_totals = sow_totals

    def to_parquet(self, path, **kwargs):
        print(f"[damage] Full realizations already saved incrementally to {path}")

    def groupby(self, by):
        if by == "sow_ind":
            return GroupByMock(self.sow_totals)
        elif by == "fd_id":
            return GroupByMock(self.mean_eal)
        else:
            raise ValueError(f"Unexpected groupby parameter: {by}")

class GroupByMock:
    """Mock groupby result returned by AggregatedEnsemble."""
    def __init__(self, df: pd.DataFrame):
        self.df = df

    def __getitem__(self, cols):
        return GroupByMock(self.df[cols])

    def sum(self):
        return self.df

    def mean(self):
        return self.df

def compute_damage_ensemble(gdf: gpd.GeoDataFrame, depth_df: pd.DataFrame) -> AggregatedEnsemble | pd.DataFrame:
    """
    Compute damage realizations and Expected Annual Loss (EAL) across 1,000 SOWs.
    Saves full realizations incrementally to Parquet to save memory.

    Parameters
    ----------
    gdf : GeoDataFrame
        Ingested building inventory.
    depth_df : pd.DataFrame
        Depth grid values sampled at each structure centroid.

    Returns
    -------
    AggregatedEnsemble
        Mock ensemble object wrapping pre-aggregated EAL stats per structure and per SOW.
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

    batch_size = 1000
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
    ground_elev_lookup = base_df["ground_elev"].to_dict()

    # Track pre-aggregated data metrics across batches
    mean_eal_list = []
    total_sow_totals = None
    writer = None

    # Run in batches
    for i in range(0, num_exposed, batch_size):
        batch_depths = exposed_depths.iloc[i : i + batch_size]
        print(f"  Processing batch {i // batch_size + 1} / {int(np.ceil(num_exposed / batch_size))}...")

        # Pass copies of pre-computed params to avoid in-place modifications across batches
        run_config["found_param"] = found_param.copy()
        run_config["stories_param"] = stories_param.copy()
        
        chunk_ens = get_loss_ensemble(
            structures_df=base_df_pd,
            depths_df=batch_depths,
            config=run_config,
            vuln_dir=PATHS.vuln_dir_i
        )
        
        # Map ground_elev and calculate absolute FFE (ffe_el)
        chunk_ens["ground_elev"] = chunk_ens["fd_id"].map(ground_elev_lookup)
        chunk_ens["ffe_el"] = chunk_ens["ground_elev"] + chunk_ens["ffe"]

        # Integrate Expected Annual Loss (EAL) across return periods
        chunk_eals = {}
        for ddf in DDFS:
            col_sub = [x for x in chunk_ens.columns if ddf + "_loss" in x]
            loss_sub = chunk_ens[col_sub].copy()
            
            # Rename columns to match what get_eal expects (e.g. loss_500, loss_100, etc.)
            loss_sub.columns = ["_".join(x.split("_")[1:]) for x in col_sub]
            
            # Extract return periods from names and sort them
            ret_per_ints = [int(x.split("_")[-1]) for x in col_sub]
            rp_list = sorted(ret_per_ints)
            
            # Calculate EAL using core library get_eal
            chunk_eals[ddf] = get_eal(loss_sub, rp_list)
            
        chunk_eals_df = pd.DataFrame.from_dict(chunk_eals)
        chunk_eals_df.columns = [x + "_eal" for x in chunk_eals_df.columns]
        
        chunk_ens_out = pd.concat([chunk_ens, chunk_eals_df], axis=1)
        chunk_ens_out = chunk_ens_out.reset_index(drop=True)

        # 1. Save this batch incrementally to disk
        table = pa.Table.from_pandas(chunk_ens_out, preserve_index=False)
        if writer is None:
            writer = pq.ParquetWriter(str(PATHS.ensemble_pqt), table.schema, compression='snappy')
        writer.write_table(table)

        # 2. Accumulate mean EAL per structure (aggregated shape is batch_size)
        chunk_mean = chunk_ens_out.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
        mean_eal_list.append(chunk_mean)

        # 3. Accumulate sum of EAL per SOW (aggregated shape is always 1,000)
        chunk_sow = chunk_ens_out.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum()
        if total_sow_totals is None:
            total_sow_totals = chunk_sow
        else:
            total_sow_totals = total_sow_totals.add(chunk_sow, fill_value=0.0)

        # Force garbage collection to free up memory from this chunk immediately
        del chunk_ens, chunk_eals_df, chunk_ens_out, table
        gc.collect()

    # Close the incremental Parquet writer
    if writer is not None:
        writer.close()

    print("[damage] Incremental simulation and Parquet writing completed successfully.")

    # Consolidate mean EAL lists
    mean_eal = pd.concat(mean_eal_list)

    return AggregatedEnsemble(mean_eal, total_sow_totals)


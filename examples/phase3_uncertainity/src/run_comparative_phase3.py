"""
run_comparative_phase3.py
=========================
Runs the Phase 3 pipeline twice:
1. Using the NSI inventory (d:\\Kuliahhh\\SEMSTER 6\\GIS\\database\\BRAY_BAYOU_DATA\\nsi_harris_county.geojson)
2. Using the HCAD inventory (d:\\Kuliahhh\\SEMSTER 6\\GIS\\database\\BRAY_BAYOU_DATA\\hgac_harris_county.gpkg)

Generates a unified Markdown summary and a single comparative PDF report containing two sections.
"""

from __future__ import annotations

import sys
import os
import time
from pathlib import Path
import pandas as pd
import geopandas as gpd
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

# Ensure local src directory is in the path
sys.path.append(str(Path(__file__).resolve().parent))

from config import PATHS, HGAC_CRS, ANALYSIS_CRS, SOWS, COEF_VAR, RPS
from unsafe.ddfs import process_naccs, process_hazus
import ingest
import health_check
import hazard
import damage
import report as report_mod

# Import ReportLab for PDF generation
from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors
import matplotlib.pyplot as plt
import seaborn as sns

def generate_comparative_charts(ensemble_df: pd.DataFrame,
                                base_df: gpd.GeoDataFrame,
                                flags_summary: pd.DataFrame | None,
                                output_dir: Path,
                                suffix: str) -> dict[str, Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    chart_paths = {}

    # Set style
    try:
        sns.set_theme(style="whitegrid")
    except Exception:
        pass

    # 1. Archetype damage grouped bar plot
    try:
        fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
        mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
        base_df_copy = base_df.copy()
        base_df_copy["ddf_key"] = report_mod.assign_archetype(base_df_copy["stories"], base_df_copy["foundation"])
        merged = base_df_copy.join(mean_eal, how="left")
        merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
        merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
        
        by_key = (merged.groupby("ddf_key")
                  .agg(total_naccs=("naccs_eal", "sum"),
                       total_hazus=("hazus_eal", "sum"))
                  .reset_index())
        by_key_melted = by_key.melt(id_vars="ddf_key", var_name="Model", value_name="EAL_USD")
        by_key_melted["EAL_Millions"] = by_key_melted["EAL_USD"] / 1e6
        by_key_melted["Model"] = by_key_melted["Model"].map({"total_naccs": "NACCS", "total_hazus": "Hazus"})
        
        try:
            sns.barplot(
                data=by_key_melted, 
                x="EAL_Millions", 
                y="ddf_key", 
                hue="Model", 
                palette={"NACCS": "#2b6cb0", "Hazus": "#ed8936"}, 
                ax=ax
            )
        except Exception:
            keys = by_key["ddf_key"].astype(str).tolist()
            y_pos = np.arange(len(keys))
            width = 0.35
            ax.barh(y_pos - width/2, (by_key["total_naccs"] / 1e6).tolist(), width, label='NACCS', color='#2b6cb0')
            ax.barh(y_pos + width/2, (by_key["total_hazus"] / 1e6).tolist(), width, label='Hazus', color='#ed8936')
            ax.set_yticks(y_pos)
            ax.set_yticklabels(keys)

        ax.set_xlabel("Mean Expected Annual Loss ($ Millions)", fontsize=10, fontweight='bold')
        ax.set_ylabel("Archetype (DDF Key)", fontsize=10, fontweight='bold')
        ax.set_title(f"Mean EAL by Archetype ({suffix.upper()})", fontsize=12, fontweight='bold', pad=10)
        ax.legend(title="Model")
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        plt.tight_layout()
        c1_path = output_dir / f"chart1_{suffix}.png"
        plt.savefig(c1_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart1"] = c1_path
    except Exception as e:
        print(f"Failed to generate Chart 1 for {suffix}: {e}")

    # 2. KDE probability distribution
    try:
        fig, ax = plt.subplots(figsize=(8, 4), dpi=150)
        sow_totals = ensemble_df.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum() / 1e6
        sow_totals.columns = ["Hazus EAL ($M)", "NACCS EAL ($M)"]
        sns.kdeplot(data=sow_totals["NACCS EAL ($M)"], fill=True, label="NACCS EAL", color="#2b6cb0", alpha=0.5, ax=ax)
        sns.kdeplot(data=sow_totals["Hazus EAL ($M)"], fill=True, label="Hazus EAL", color="#ed8936", alpha=0.5, ax=ax)
        ax.set_xlabel("Total EAL Realization ($ Millions)", fontsize=10, fontweight='bold')
        ax.set_ylabel("Probability Density", fontsize=10, fontweight='bold')
        ax.set_title(f"Total EAL Probability Density Distribution ({suffix.upper()})", fontsize=12, fontweight='bold', pad=10)
        ax.legend(title="Model")
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        plt.tight_layout()
        c2_path = output_dir / f"chart2_{suffix}.png"
        plt.savefig(c2_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart2"] = c2_path
    except Exception as e:
        print(f"Failed to generate Chart 2 for {suffix}: {e}")

    # 3. Spatial Map
    try:
        fig, ax = plt.subplots(figsize=(8, 6), dpi=150)
        plot_crs = "EPSG:32615"
        mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
        base_df_copy = base_df.copy()
        base_df_copy["ddf_key"] = report_mod.assign_archetype(base_df_copy["stories"], base_df_copy["foundation"])
        merged = base_df_copy.join(mean_eal, how="left")
        merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
        merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
        merged["eal_diff_k"] = (merged["naccs_eal"] - merged["hazus_eal"]) / 1_000.0
        
        flooded_proj = merged[merged["naccs_eal"] + merged["hazus_eal"] > 0].to_crs(plot_crs) if not merged.empty else gpd.GeoDataFrame(crs=plot_crs)
        dry_proj = merged[merged["naccs_eal"] + merged["hazus_eal"] <= 0].to_crs(plot_crs) if not merged.empty else gpd.GeoDataFrame(crs=plot_crs)
        
        # Downsample points for Matplotlib rendering limits
        if not dry_proj.empty:
            dry_proj_sampled = dry_proj.sample(n=min(5000, len(dry_proj)), random_state=42)
        else:
            dry_proj_sampled = dry_proj
            
        if not flooded_proj.empty:
            flooded_proj_sampled = flooded_proj.sample(n=min(15000, len(flooded_proj)), random_state=42)
        else:
            flooded_proj_sampled = flooded_proj
        
        brays_boundary_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\brays bayou new.gpkg")
        if brays_boundary_path.exists():
            boundary = gpd.read_file(brays_boundary_path).to_crs(plot_crs)
            minx, miny, maxx, maxy = boundary.total_bounds
            dx, dy = (maxx - minx) * 0.15, (maxy - miny) * 0.15
            ax.set_xlim(minx - dx, maxx + dx)
            ax.set_ylim(miny - dy, maxy + dy)
            boundary.plot(ax=ax, facecolor="#edf2f7", edgecolor="black", linewidth=1.5, zorder=2)
            
        if not dry_proj_sampled.empty:
            dry_proj_sampled.plot(ax=ax, color="#cbd5e0", markersize=0.2, alpha=0.3, zorder=3, rasterized=True)
            
        if not flooded_proj_sampled.empty:
            from matplotlib.colors import CenteredNorm
            abs_diff = flooded_proj_sampled["eal_diff_k"].abs()
            max_diff = max(1.0, abs_diff.quantile(0.99))
            flooded_proj_sampled.plot(
                ax=ax,
                column="eal_diff_k",
                cmap="RdBu_r",
                norm=CenteredNorm(vcenter=0.0, halfrange=max_diff),
                markersize=1.2,
                alpha=0.9,
                zorder=4,
                legend=True,
                legend_kwds={"label": "EAL Difference (NACCS - Hazus) ($K / Year)", "orientation": "horizontal", "pad": 0.08},
                rasterized=True
            )

        ax.set_title(f"Spatial Distribution of EAL Discrepancies ({suffix.upper()})", fontsize=12, fontweight='bold', pad=10)
        ax.set_axis_off()
        plt.tight_layout()
        c4_path = output_dir / f"chart4_{suffix}.png"
        plt.savefig(c4_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart4"] = c4_path
    except Exception as e:
        print(f"Failed to generate Chart 4 for {suffix}: {e}")

    return chart_paths

def run_simulation(inventory_path: Path, suffix: str, limit: int) -> tuple[pd.DataFrame, gpd.GeoDataFrame, pd.DataFrame]:
    print(f"\n=================== RUNNING SIMULATION FOR {suffix.upper()} ===================")
    PATHS.set_suffix(suffix)
    
    # 2. Ingest building dataset
    print(f"Loading building dataset from: {inventory_path}")
    gdf = ingest.load_hgac(inventory_path, limit=limit)
    print(f"  Total raw structures loaded: {len(gdf):,}")

    # Filter out active and residential structures
    gdf = ingest.filter_active_structures(gdf)
    gdf = ingest.filter_residential_structures(gdf)
    
    # Run data health check
    gdf_checked, health_summary = health_check.run_health_check(gdf)

    # 3. Sample depths
    print(f"Sampling flood depths from FileGDB...")
    sampled_depth_df = hazard.sample_all_depths(gdf_checked)

    # Map return periods to year intervals
    year_cols = []
    for col in sampled_depth_df.columns:
        yr = str(round(100 / float(col.replace('_', '.'))))
        year_cols.append(yr)
    sampled_depth_df.columns = year_cols
    sampled_depth_df = sampled_depth_df.loc[sampled_depth_df.index.isin(gdf_checked["bldg_id"])]

    # 4. Execute damage ensemble
    print("Running Monte Carlo damage simulations...")
    ensemble_df = damage.compute_damage_ensemble(gdf_checked, sampled_depth_df)

    # 5. Save parquet base_df.pqt
    base_df = gdf_checked.set_index("bldg_id")
    base_df = base_df.to_crs(ANALYSIS_CRS)
    
    # Spatial join with tracts
    tracts_gpkg = r"d:\Kuliahhh\SEMSTER 6\GIS\database\clipped_tract_bayou.gpkg"
    tracts = gpd.read_file(tracts_gpkg)
    tracts_proj = tracts.to_crs(ANALYSIS_CRS)[["GEOID", "NAMELSAD", "geometry"]]
    joined = gpd.sjoin(base_df, tracts_proj, how="left", predicate="within")
    base_df["GEOID"] = joined["GEOID"]
    base_df["NAMELSAD"] = joined["NAMELSAD"]
    base_df.to_parquet(PATHS.base_df_pqt)
    print(f"  Saved base_df -> {PATHS.base_df_pqt}")
    
    # Load ensemble back from parquet if batching was used
    if isinstance(ensemble_df, damage.AggregatedEnsemble):
        print("Reading aggregated ensemble results...")
        ens_df = pd.read_parquet(PATHS.ensemble_pqt)
    else:
        ens_df = ensemble_df
        
    return ens_df, base_df, health_summary

def main():
    limit = 0  # 0 means no limit (process all structures)
    
    nsi_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\BRAY_BAYOU_DATA\nsi_harris_county.geojson")
    hcad_path = Path(r"d:\Kuliahhh\SEMSTER 6\GIS\database\BRAY_BAYOU_DATA\hgac_harris_county.gpkg")
    
    # 1. Preprocess curves (NACCS & Hazus) once
    print("[Prep] Preprocessing vulnerability curves...")
    process_naccs(PATHS.vuln_dir_uz, PATHS.vuln_dir_i)
    process_hazus(PATHS.vuln_dir_uz, PATHS.vuln_dir_i, unif_unc=0.3)
    
    # 2. Run NSI Run
    nsi_ens, nsi_base, nsi_flags = run_simulation(nsi_path, "nsi", limit)
    
    # 3. Run HCAD Run
    hcad_ens, hcad_base, hcad_flags = run_simulation(hcad_path, "hcad", limit)
    
    # 4. Generate Matplotlib Charts for both
    temp_charts_dir = PATHS.outputs_dir / "temp_charts"
    temp_charts_dir.mkdir(parents=True, exist_ok=True)
    nsi_charts = generate_comparative_charts(nsi_ens, nsi_base, nsi_flags, temp_charts_dir, "nsi")
    hcad_charts = generate_comparative_charts(hcad_ens, hcad_base, hcad_flags, temp_charts_dir, "hcad")
    
    # 5. Build combined Markdown report
    print("\n[Report] Building combined Markdown summary...")
    md_lines = [
        "# Phase 3 — Comparative Uncertainty Flood Damage Summary\n",
        "This report compiles and compares Risk Expected Annual Loss (EAL) simulations under uncertainty for single-family residential structures using two alternative building inventories: **NSI** and **HCAD**.\n",
        "## Executive Summary Comparisons",
        f"• **NSI Total Mean EAL (NACCS):** ${nsi_ens.groupby('sow_ind')['naccs_eal'].sum().mean()/1e6:.3f}M",
        f"• **HCAD Total Mean EAL (NACCS):** ${hcad_ens.groupby('sow_ind')['naccs_eal'].sum().mean()/1e6:.3f}M\n",
        "---",
        "## SECTION 1: NSI Building Inventory Results\n",
        report_mod.build_summary(nsi_ens, nsi_base, nsi_flags, outputs_dir=None),
        "\n---",
        "## SECTION 2: HCAD Building Inventory Results\n",
        report_mod.build_summary(hcad_ens, hcad_base, hcad_flags, outputs_dir=None)
    ]
    summary_path = PATHS.outputs_dir / "phase3_comparative_summary.md"
    summary_path.write_text("\n".join(md_lines), encoding="utf-8")
    print(f"Unified Markdown summary written to: {summary_path}")
    
    # 6. Build combined PDF report
    print("\n[Report] Compiling comparative PDF report...")
    pdf_path = PATHS.outputs_dir / "phase3_comparative_report.pdf"
    
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=letter,
        leftMargin=40, rightMargin=40, topMargin=40, bottomMargin=40
    )
    
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        'Title', parent=styles['Title'], fontName='Helvetica-Bold', fontSize=18, leading=22, textColor=colors.HexColor('#1a365d'), alignment=0, spaceAfter=15
    )
    h1_style = ParagraphStyle(
        'H1', parent=styles['Heading1'], fontName='Helvetica-Bold', fontSize=13, leading=16, textColor=colors.HexColor('#2b6cb0'), spaceBefore=12, spaceAfter=6, keepWithNext=True
    )
    body_style = ParagraphStyle(
        'Body', parent=styles['BodyText'], fontName='Helvetica', fontSize=9.5, leading=13, textColor=colors.HexColor('#2d3748'), spaceAfter=8
    )
    bold_body_style = ParagraphStyle(
        'BoldBody', parent=body_style, fontName='Helvetica-Bold'
    )
    caption_style = ParagraphStyle(
        'Caption', parent=styles['BodyText'], fontName='Helvetica-Oblique', fontSize=8, leading=10, textColor=colors.HexColor('#718096'), alignment=1, spaceAfter=10
    )
    
    table_header_style = ParagraphStyle('TH', parent=styles['Normal'], fontName='Helvetica-Bold', fontSize=8, leading=10, textColor=colors.whitesmoke)
    table_cell_style = ParagraphStyle('TC', parent=styles['Normal'], fontName='Helvetica', fontSize=8, leading=10, textColor=colors.HexColor('#2d3748'))
    table_cell_right_style = ParagraphStyle('TCR', parent=table_cell_style, alignment=2)
    
    table_style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a365d')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, -1), 4),
        ('TOPPADDING', (0, 0), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f7fafc'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ])
    
    story = []
    
    # Title Page
    story.append(Paragraph("Comparative Analysis: NSI vs. HCAD under Uncertainty", title_style))
    story.append(Paragraph(
        "This report delivers a comparative Expected Annual Loss (EAL) risk profile for single-family residential "
        "properties in the Brays Bayou Watershed. It evaluates differences between the National Structure Inventory (NSI) "
        "and local Harris County Appraisal District (HCAD) databases under 1,000 Monte Carlo simulation states of the world.",
        body_style
    ))
    story.append(Spacer(1, 10))
    
    # Executive Summary Table
    story.append(Paragraph("Executive Summary: Total EAL Comparison ($ Millions)", h1_style))
    
    nsi_sow = nsi_ens.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum() / 1e6
    hcad_sow = hcad_ens.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum() / 1e6
    
    sum_data = [
        [Paragraph("Inventory", table_header_style), Paragraph("DDF", table_header_style), Paragraph("Mean EAL ($M)", table_header_style), Paragraph("5th Pctl ($M)", table_header_style), Paragraph("95th Pctl ($M)", table_header_style)],
        [Paragraph("NSI", table_cell_style), Paragraph("NACCS", table_cell_style), Paragraph(f"${nsi_sow['naccs_eal'].mean():.3f}", table_cell_right_style), Paragraph(f"${nsi_sow['naccs_eal'].quantile(0.05):.3f}", table_cell_right_style), Paragraph(f"${nsi_sow['naccs_eal'].quantile(0.95):.3f}", table_cell_right_style)],
        [Paragraph("NSI", table_cell_style), Paragraph("Hazus", table_cell_style), Paragraph(f"${nsi_sow['hazus_eal'].mean():.3f}", table_cell_right_style), Paragraph(f"${nsi_sow['hazus_eal'].quantile(0.05):.3f}", table_cell_right_style), Paragraph(f"${nsi_sow['hazus_eal'].quantile(0.95):.3f}", table_cell_right_style)],
        [Paragraph("HCAD", table_cell_style), Paragraph("NACCS", table_cell_style), Paragraph(f"${hcad_sow['naccs_eal'].mean():.3f}", table_cell_right_style), Paragraph(f"${hcad_sow['naccs_eal'].quantile(0.05):.3f}", table_cell_right_style), Paragraph(f"${hcad_sow['naccs_eal'].quantile(0.95):.3f}", table_cell_right_style)],
        [Paragraph("HCAD", table_cell_style), Paragraph("Hazus", table_cell_style), Paragraph(f"${hcad_sow['hazus_eal'].mean():.3f}", table_cell_right_style), Paragraph(f"${hcad_sow['hazus_eal'].quantile(0.05):.3f}", table_cell_right_style), Paragraph(f"${hcad_sow['hazus_eal'].quantile(0.95):.3f}", table_cell_right_style)],
    ]
    t_summary = Table(sum_data, colWidths=[100, 100, 110, 110, 110])
    t_summary.setStyle(table_style)
    story.append(t_summary)
    story.append(PageBreak())
    
    # ------------------ SECTION 1: NSI ------------------
    story.append(Paragraph("SECTION 1: NSI Building Inventory Results", title_style))
    story.append(Paragraph(f"Analysis based on <b>{len(nsi_base):,}</b> residential structures from the NSI database.", body_style))
    
    if nsi_charts.get("chart1"):
        story.append(Image(str(nsi_charts["chart1"]), width=440, height=220))
        story.append(Paragraph("<b>Figure 1.1:</b> Archetype Mean EAL distribution (NSI).", caption_style))
        
    if nsi_charts.get("chart2"):
        story.append(Image(str(nsi_charts["chart2"]), width=440, height=220))
        story.append(Paragraph("<b>Figure 1.2:</b> Total EAL probability density distribution (NSI).", caption_style))
        
    story.append(PageBreak())
    story.append(Paragraph("NSI Spatial Profile", h1_style))
    if nsi_charts.get("chart4"):
        story.append(Image(str(nsi_charts["chart4"]), width=440, height=330))
        story.append(Paragraph("<b>Figure 1.3:</b> Spatial map of EAL differences (NACCS - Hazus) for NSI inventory.", caption_style))
    story.append(PageBreak())
    
    # ------------------ SECTION 2: HCAD ------------------
    story.append(Paragraph("SECTION 2: HCAD Building Inventory Results", title_style))
    story.append(Paragraph(f"Analysis based on <b>{len(hcad_base):,}</b> residential structures from the local HCAD database.", body_style))
    
    if hcad_charts.get("chart1"):
        story.append(Image(str(hcad_charts["chart1"]), width=440, height=220))
        story.append(Paragraph("<b>Figure 2.1:</b> Archetype Mean EAL distribution (HCAD).", caption_style))
        
    if hcad_charts.get("chart2"):
        story.append(Image(str(hcad_charts["chart2"]), width=440, height=220))
        story.append(Paragraph("<b>Figure 2.2:</b> Total EAL probability density distribution (HCAD).", caption_style))
        
    story.append(PageBreak())
    story.append(Paragraph("HCAD Spatial Profile", h1_style))
    if hcad_charts.get("chart4"):
        story.append(Image(str(hcad_charts["chart4"]), width=440, height=330))
        story.append(Paragraph("<b>Figure 2.3:</b> Spatial map of EAL differences (NACCS - Hazus) for HCAD inventory.", caption_style))
        
    doc.build(story)
    print(f"PDF report successfully compiled -> {pdf_path}")
    
    # 7. Clean up temp chart files
    print("Cleaning up temporary chart image files...")
    for img_path in list(nsi_charts.values()) + list(hcad_charts.values()):
        if img_path and Path(img_path).exists():
            try:
                os.remove(img_path)
            except Exception as e:
                print(f"Failed to delete {img_path}: {e}")
    if temp_charts_dir.exists():
        try:
            os.rmdir(temp_charts_dir)
        except Exception as e:
            print(f"Failed to delete temp dir {temp_charts_dir}: {e}")
            
    print("\nPipeline execution and comparative reporting finished successfully!")

if __name__ == "__main__":
    main()

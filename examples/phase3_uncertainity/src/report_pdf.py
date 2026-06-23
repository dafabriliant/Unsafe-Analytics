"""
report_pdf.py
=============
Generate premium PDF report with data visualization charts for the Phase 3 pipeline.
Plots:
  - Chart 1: Grouped Bar Chart comparing archetype total EAL.
  - Chart 2: KDE probability distribution comparing EAL uncertainty propagation.
  - Chart 3: Health check QA anomalies bar plot.
  - Chart 4: Spatial map displaying the difference in mean EAL (NACCS - Hazus).
"""

from __future__ import annotations

import os
from pathlib import Path
import matplotlib.pyplot as plt
import seaborn as sns
import numpy as np
import pandas as pd
import geopandas as gpd

from reportlab.lib.pagesizes import letter
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image, PageBreak, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib import colors

import report as report_mod

def generate_charts(ensemble_df: pd.DataFrame,
                    base_df: gpd.GeoDataFrame,
                    flags_summary: pd.DataFrame | None,
                    output_dir: Path) -> dict[str, Path | None]:
    """
    Generate matplotlib visualization charts for Phase 3 EAL comparisons.
    If chart generation fails (e.g. due to Matplotlib/Freetype library issues on Windows),
    we handle the exception gracefully and return None for that chart.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    chart_paths = {"chart1": None, "chart2": None, "chart3": None, "chart4": None}

    try:
        sns.set_theme(style="whitegrid")
    except Exception:
        pass

    # 1. Expected Annual Loss by Archetype (grouped bar plot)
    try:
        print("[report_pdf] Generating Chart 1 (Archetype damages)...")
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
        
        # Process structure level mean EAL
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
        by_key_melted = by_key_melted.sort_values(["ddf_key", "Model"])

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
            # Fallback to pure matplotlib horizontal bar
            keys = by_key["ddf_key"].astype(str).tolist()
            y_pos = np.arange(len(keys))
            width = 0.35
            naccs_vals = (by_key["total_naccs"] / 1e6).tolist()
            hazus_vals = (by_key["total_hazus"] / 1e6).tolist()
            ax.barh(y_pos - width/2, naccs_vals, width, label='NACCS', color='#2b6cb0')
            ax.barh(y_pos + width/2, hazus_vals, width, label='Hazus', color='#ed8936')
            ax.set_yticks(y_pos)
            ax.set_yticklabels(keys)
            ax.legend(title="Model")

        ax.set_xlabel("Mean Expected Annual Loss ($ Millions)", fontsize=11, fontweight='bold')
        ax.set_ylabel("Archetype (DDF Key)", fontsize=11, fontweight='bold')
        ax.set_title("Total Mean EAL: NACCS vs. Hazus by Archetype", fontsize=13, fontweight='bold', pad=15)
        ax.legend(title="Model")
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        plt.tight_layout()
        chart1_path = output_dir / "temp_chart1.png"
        plt.savefig(chart1_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart1"] = chart1_path
    except Exception as e:
        print(f"[report_pdf] Warning: Failed to generate Chart 1: {e}")

    # 2. Total EAL Probability Density Distribution (KDE curves)
    try:
        print("[report_pdf] Generating Chart 2 (EAL KDE curves)...")
        fig, ax = plt.subplots(figsize=(8.5, 4.5), dpi=150)
        
        sow_totals = ensemble_df.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum() / 1e6
        sow_totals.columns = ["Hazus EAL ($M)", "NACCS EAL ($M)"]
        
        sns.kdeplot(data=sow_totals["NACCS EAL ($M)"], fill=True, label="NACCS EAL", color="#2b6cb0", alpha=0.5, ax=ax)
        sns.kdeplot(data=sow_totals["Hazus EAL ($M)"], fill=True, label="Hazus EAL", color="#ed8936", alpha=0.5, ax=ax)
        
        ax.set_xlabel("Total EAL Realization ($ Millions)", fontsize=11, fontweight='bold')
        ax.set_ylabel("Probability Density", fontsize=11, fontweight='bold')
        ax.set_title("Total EAL Probability Distribution under Uncertainty", fontsize=13, fontweight='bold', pad=15)
        ax.legend(title="Model Ensemble")
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        plt.tight_layout()
        chart2_path = output_dir / "temp_chart2.png"
        plt.savefig(chart2_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart2"] = chart2_path
    except Exception as e:
        print(f"[report_pdf] Warning: Failed to generate Chart 2: {e}")

    # 3. QA Flags summary chart
    try:
        print("[report_pdf] Generating Chart 3 (QA flags)...")
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
        if flags_summary is not None and not flags_summary.empty:
            individual_flags = flags_summary[flags_summary["check"] != "ANY flag"].copy()
            try:
                sns.barplot(data=individual_flags, x="n_flagged", y="check", hue="check", palette="magma", legend=False, ax=ax)
            except Exception:
                checks = individual_flags["check"].tolist()
                counts = individual_flags["n_flagged"].tolist()
                y_pos = np.arange(len(checks))
                ax.barh(y_pos, counts, color='#805ad5')
                ax.set_yticks(y_pos)
                ax.set_yticklabels(checks)
                
            ax.set_xlabel("Number of Flagged Structures", fontsize=11, fontweight='bold')
            ax.set_ylabel("QA Health Check", fontsize=11, fontweight='bold')
            ax.set_title("NSI/HGAC Building QA Flags", fontsize=13, fontweight='bold', pad=15)
            ax.spines['top'].set_visible(False)
            ax.spines['right'].set_visible(False)
            plt.tight_layout()
        else:
            ax.text(0.5, 0.5, "No QA Flags Found", ha='center', va='center', fontsize=14)
            ax.set_axis_off()
        chart3_path = output_dir / "temp_chart3.png"
        plt.savefig(chart3_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart3"] = chart3_path
    except Exception as e:
        print(f"[report_pdf] Warning: Failed to generate Chart 3: {e}")

    # 4. Spatial Map of EAL Differences (NACCS - Hazus)
    try:
        print("[report_pdf] Generating Chart 4 (Spatial Map)...")
        fig, ax = plt.subplots(figsize=(8, 6), dpi=150)
        plot_crs = "EPSG:32615" # UTM 15N
        
        # Calculate Mean EAL difference per structure (in thousands of USD)
        mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
        base_df_copy = base_df.copy()
        base_df_copy["ddf_key"] = report_mod.assign_archetype(base_df_copy["stories"], base_df_copy["foundation"])
        merged = base_df_copy.join(mean_eal, how="left")
        merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
        merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
        merged["eal_diff_k"] = (merged["naccs_eal"] - merged["hazus_eal"]) / 1_000.0
        
        flooded_proj = merged[merged["naccs_eal"] + merged["hazus_eal"] > 0].to_crs(plot_crs) if not merged.empty else gpd.GeoDataFrame(crs=plot_crs)
        dry_proj = merged[merged["naccs_eal"] + merged["hazus_eal"] <= 0].to_crs(plot_crs) if not merged.empty else gpd.GeoDataFrame(crs=plot_crs)
        
        # Downsample points to avoid memory allocation limit / Access Violation (0xC0000005) in Matplotlib
        if not dry_proj.empty:
            dry_sample_size = min(5000, len(dry_proj))
            dry_proj_sampled = dry_proj.sample(n=dry_sample_size, random_state=42)
        else:
            dry_proj_sampled = dry_proj
            
        if not flooded_proj.empty:
            flooded_sample_size = min(15000, len(flooded_proj))
            flooded_proj_sampled = flooded_proj.sample(n=flooded_sample_size, random_state=42)
        else:
            flooded_proj_sampled = flooded_proj
        
        repo_root = Path(__file__).resolve().parents[4]
        brays_boundary_path = repo_root / "database" / "brays bayou.gpkg"
        harris_boundary_path = repo_root / "Unsafe-Analytics" / "examples" / "phase1_deterministic" / "data" / "harris_boundary.geojson"
        houston_nb_path = repo_root / "database" / "kx-houston-texas-neighborhoods-SHP" / "houston-texas-neighborhoods.shp"
        boundary = None
        boundary_label = "Harris County"
        
        try:
            if brays_boundary_path.exists():
                boundary = gpd.read_file(brays_boundary_path).to_crs(plot_crs)
                boundary_label = "Brays Bayou Watershed"
            elif harris_boundary_path.exists():
                boundary = gpd.read_file(harris_boundary_path).to_crs(plot_crs)
                boundary_label = "Harris County"
            elif houston_nb_path.exists():
                boundary = gpd.read_file(houston_nb_path).to_crs(plot_crs)
                boundary_label = "Houston Neighborhoods"
            else:
                # Fallback: construct convex hull from the structures to define a background bounding box
                all_pts = pd.concat([flooded_proj_sampled, dry_proj_sampled])
                if not all_pts.empty:
                    boundary = gpd.GeoDataFrame(geometry=[all_pts.unary_union.convex_hull], crs=plot_crs)
                    boundary_label = "Study Area Boundary"
        except Exception as e:
            print(f"[report_pdf] Warning: failed to construct/load boundary context: {e}")
            boundary = None
            
        # Plot background context
        if boundary is not None and not boundary.empty:
            # Crop the viewport to the extent of boundary plus a small buffer
            minx, miny, maxx, maxy = boundary.total_bounds
            dx, dy = (maxx - minx) * 0.15, (maxy - miny) * 0.15
            ax.set_xlim(minx - dx, maxx + dx)
            ax.set_ylim(miny - dy, maxy + dy)
            
            boundary.plot(ax=ax, facecolor="#edf2f7", edgecolor="black", linewidth=1.8, zorder=2, label=boundary_label)
            
        # Plot dry structures
        if not dry_proj_sampled.empty:
            dry_proj_sampled.plot(ax=ax, color="#cbd5e0", markersize=0.2, alpha=0.3, zorder=3, label="Dry Structures", rasterized=True)
            
        # Plot spatial EAL difference
        if not flooded_proj_sampled.empty:
            from matplotlib.colors import CenteredNorm
            abs_diff = flooded_proj_sampled["eal_diff_k"].abs()
            max_diff = max(1.0, abs_diff.quantile(0.99))
            
            flooded_proj_sampled.plot(
                ax=ax,
                column="eal_diff_k",
                cmap="RdBu_r", # Red = NACCS higher, Blue = Hazus higher
                norm=CenteredNorm(vcenter=0.0, halfrange=max_diff),
                markersize=1.5,
                alpha=0.9,
                zorder=4,
                legend=True,
                legend_kwds={
                    "label": "EAL Model Difference: NACCS - Hazus ($ Thousands / Year)", 
                    "orientation": "horizontal", 
                    "pad": 0.08
                },
                rasterized=True
            )

        title_suffix = "in Brays Bayou Watershed (Houston, TX)" if boundary_label == "Brays Bayou Watershed" else "in Harris County (Houston, TX)"
        ax.set_title(f"Spatial Distribution of EAL Discrepancies\n(NACCS Mean EAL - Hazus Mean EAL) {title_suffix}", fontsize=13, fontweight='bold', pad=15)
        ax.set_axis_off()
        plt.tight_layout()
        chart4_path = output_dir / "temp_chart4.png"
        plt.savefig(chart4_path, bbox_inches='tight', dpi=150)
        plt.close(fig)
        chart_paths["chart4"] = chart4_path
    except Exception as e:
        print(f"[report_pdf] Warning: Failed to generate Chart 4: {e}")

    return chart_paths

def build_pdf_report(ensemble_df: pd.DataFrame,
                      base_df: gpd.GeoDataFrame,
                      flags_summary: pd.DataFrame | None,
                      output_pdf_path: Path,
                      chart_paths: dict[str, Path],
                      tract_stats: pd.DataFrame | None = None) -> None:
    """Compile PDF report elements into ReportLab template."""
    doc = SimpleDocTemplate(
        str(output_pdf_path),
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    styles = getSampleStyleSheet()

    title_style = ParagraphStyle(
        'ReportTitle', parent=styles['Title'], fontName='Helvetica-Bold',
        fontSize=20, leading=24, textColor=colors.HexColor('#1a365d'), spaceAfter=15, alignment=0
    )
    h1_style = ParagraphStyle(
        'Heading1', parent=styles['Heading1'], fontName='Helvetica-Bold',
        fontSize=14, leading=18, textColor=colors.HexColor('#2b6cb0'), spaceBefore=15, spaceAfter=8, keepWithNext=True
    )
    body_style = ParagraphStyle(
        'BodyText', parent=styles['BodyText'], fontName='Helvetica',
        fontSize=10, leading=14, textColor=colors.HexColor('#2d3748'), spaceAfter=10
    )
    bold_body_style = ParagraphStyle(
        'BoldBodyText', parent=body_style, fontName='Helvetica-Bold'
    )
    caption_style = ParagraphStyle(
        'Caption', parent=styles['BodyText'], fontName='Helvetica-Oblique',
        fontSize=8.5, leading=11, textColor=colors.HexColor('#718096'), spaceAfter=15, alignment=1, keepWithNext=True
    )
    table_header_style = ParagraphStyle(
        'TableHeader', parent=styles['Normal'], fontName='Helvetica-Bold',
        fontSize=9, leading=11, textColor=colors.whitesmoke
    )
    table_cell_style = ParagraphStyle(
        'TableCell', parent=styles['Normal'], fontName='Helvetica',
        fontSize=9, leading=11, textColor=colors.HexColor('#2d3748')
    )
    table_cell_right_style = ParagraphStyle(
        'TableCellRight', parent=table_cell_style, alignment=2
    )

    table_style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a365d')),
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
        ('TOPPADDING', (0, 1), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f7fafc'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')),
    ])

    story = []

    # ==========================================
    # PAGE 1: TITLE & EXECUTIVE SUMMARY
    # ==========================================
    story.append(Paragraph("Phase 3 — Uncertainty Propagation Flood Damage Analysis", title_style))
    story.append(Paragraph(
        "<b>Case Study Area:</b> Harris County, Houston, TX<br/>"
        "<b>Hazard Model:</b> Hurricane Harvey Multi-RP Synthetic Grid (10, 50, 100, 500-year events)<br/>"
        "<b>Methodology:</b> Expected Annual Loss (EAL) under Monte Carlo parametric uncertainty (1000 SOWs)<br/>"
        "<b>Report Generated:</b> June 2026", body_style
    ))
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Executive Summary & Key Results", h1_style))
    n = len(base_df)
    
    sow_totals = ensemble_df.groupby("sow_ind")[["hazus_eal", "naccs_eal"]].sum()
    sow_totals_m = sow_totals / 1_000_000.0
    
    mean_naccs = sow_totals_m["naccs_eal"].mean()
    median_naccs = sow_totals_m["naccs_eal"].median()
    p5_naccs = sow_totals_m["naccs_eal"].quantile(0.05)
    p95_naccs = sow_totals_m["naccs_eal"].quantile(0.95)
    
    mean_hazus = sow_totals_m["hazus_eal"].mean()
    median_hazus = sow_totals_m["hazus_eal"].median()
    p5_hazus = sow_totals_m["hazus_eal"].quantile(0.05)
    p95_hazus = sow_totals_m["hazus_eal"].quantile(0.95)
    
    mean_diff = mean_naccs - mean_hazus
    pct_mean_diff = (mean_diff / mean_hazus * 100) if mean_hazus else 0.0

    mean_naccs_per_struct = (sow_totals["naccs_eal"].mean() / n) if n else 0.0
    mean_hazus_per_struct = (sow_totals["hazus_eal"].mean() / n) if n else 0.0

    exec_summary_text = (
        f"This report outlines Expected Annual Loss (EAL) comparisons under parametric uncertainty "
        f"for local building inventory structures in Harris County. Uncertainty is propagated across 1,000 SOW realizations "
        f"for First Floor Elevation (FFE) and structure replacement values.<br/><br/>"
        f"Evaluating <b>{n:,}</b> structures, the model ensembles reveal key statistical discrepancies:<br/>"
        f"• <b>NACCS Total EAL:</b> Mean of <b>${mean_naccs:.2f}M</b> (Median: ${median_naccs:.2f}M, 90% CI: ${p5_naccs:.2f}M to ${p95_naccs:.2f}M), averaging <b>${mean_naccs_per_struct:,.2f}</b> per structure.<br/>"
        f"• <b>Hazus Total EAL:</b> Mean of <b>${mean_hazus:.2f}M</b> (Median: ${median_hazus:.2f}M, 90% CI: ${p5_hazus:.2f}M to ${p95_hazus:.2f}M), averaging <b>${mean_hazus_per_struct:,.2f}</b> per structure.<br/>"
        f"• <b>Model Discrepancy:</b> NACCS EAL mean is <b>{mean_diff:+.2f} $M ({pct_mean_diff:+.1f}%)</b> relative to Hazus."
    )
    story.append(Paragraph(exec_summary_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 1
    if chart_paths.get("chart1") and Path(chart_paths["chart1"]).exists():
        story.append(Image(str(chart_paths["chart1"]), width=450, height=253))
        story.append(Paragraph("<b>Figure 1:</b> Distribution of Mean Expected Annual Loss (EAL) by archetype.", caption_style))
    else:
        story.append(Paragraph("<b>[Chart 1: Generation Omitted / Failed]</b>", caption_style))
    story.append(Spacer(1, 8))

    # Add Table 1: Archetypes
    story.append(Paragraph("<b>Table 1:</b> Summary of Expected Annual Loss (EAL) by structural archetype", bold_body_style))
    
    mean_eal = ensemble_df.groupby("fd_id")[["hazus_eal", "naccs_eal"]].mean()
    base_df_copy = base_df.copy()
    base_df_copy["ddf_key"] = report_mod.assign_archetype(base_df_copy["stories"], base_df_copy["foundation"])
    merged = base_df_copy.join(mean_eal, how="left")
    merged["naccs_eal"] = merged["naccs_eal"].fillna(0.0)
    merged["hazus_eal"] = merged["hazus_eal"].fillna(0.0)
    
    by_key = (merged.groupby("ddf_key")
              .agg(n=("structure_val", "size"),
                   flooded=("naccs_eal", lambda s: int((s > 0).sum())),
                   total_naccs=("naccs_eal", "sum"),
                   total_hazus=("hazus_eal", "sum"),
                   total_val=("structure_val", "sum"))
              .reset_index()
              .sort_values("total_naccs", ascending=False))
    
    t1_data = [[Paragraph("DDF Archetype Key", table_header_style), 
                Paragraph("Structures", table_header_style), 
                Paragraph("Flooded", table_header_style), 
                Paragraph("NACCS EAL ($M)", table_header_style),
                Paragraph("Hazus EAL ($M)", table_header_style),
                Paragraph("NACCS EAL/Struct", table_header_style),
                Paragraph("Hazus EAL/Struct", table_header_style),
                Paragraph("Difference ($M)", table_header_style)]]
    for _, r in by_key.iterrows():
        naccs_m = r['total_naccs'] / 1e6
        hazus_m = r['total_hazus'] / 1e6
        diff_m = naccs_m - hazus_m
        
        naccs_eal_per_bldg = r['total_naccs'] / r['n']
        hazus_eal_per_bldg = r['total_hazus'] / r['n']
        naccs_eadr = (r['total_naccs'] / r['total_val'] * 100) if r['total_val'] else 0.0
        hazus_eadr = (r['total_hazus'] / r['total_val'] * 100) if r['total_val'] else 0.0
        
        naccs_display = f"${naccs_eal_per_bldg:,.0f} ({naccs_eadr:.3f}%)"
        hazus_display = f"${hazus_eal_per_bldg:,.0f} ({hazus_eadr:.3f}%)"

        t1_data.append([
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{int(r['n']):,}", table_cell_right_style),
            Paragraph(f"{int(r['flooded']):,}", table_cell_right_style),
            Paragraph(f"${naccs_m:.4f}", table_cell_right_style),
            Paragraph(f"${hazus_m:.4f}", table_cell_right_style),
            Paragraph(naccs_display, table_cell_right_style),
            Paragraph(hazus_display, table_cell_right_style),
            Paragraph(f"${diff_m:+.4f}", table_cell_right_style)
        ])
    
    table1 = Table(t1_data, colWidths=[55, 55, 50, 67, 67, 85, 85, 68])
    table1.setStyle(table_style)
    story.append(table1)

    story.append(PageBreak())

    # ==========================================
    # PAGE 2: TOTAL EAL DISTRIBUTIONS & TOP STRUCTURES
    # ==========================================
    story.append(Paragraph("2. EAL Realizations & Uncertainty Distribution Comparison", h1_style))
    dist_text = (
        "The probability density curves below visualize the full distribution of total EAL simulated across all 1,000 SOWs. "
        "This plots how uncertainty propagates in both models. The NACCS ensemble models coastal vulnerabilities "
        "and generally exhibits wider variances and distinct distribution patterns compared to standard riverine Hazus functions."
    )
    story.append(Paragraph(dist_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 2
    if chart_paths.get("chart2") and Path(chart_paths["chart2"]).exists():
        story.append(Image(str(chart_paths["chart2"]), width=450, height=238))
        story.append(Paragraph("<b>Figure 2:</b> Cumulative probability distribution comparison of total Expected Annual Loss (EAL) realizations.", caption_style))
    else:
        story.append(Paragraph("<b>[Chart 2: Generation Omitted / Failed]</b>", caption_style))
    story.append(Spacer(1, 12))

    story.append(PageBreak())

    story.append(Paragraph("3. Top 5 Most-Exposed Structures", h1_style))
    story.append(Paragraph("<b>Category A: Top Structures Sorted by Inundation Depth</b>", bold_body_style))
    story.append(Spacer(1, 4))
    
    top_inund = merged.nlargest(5, "inundation_ft")[
        ["ddf_key", "structure_val", "inundation_ft", "naccs_eal", "hazus_eal"]
    ].reset_index()
    
    t_inund_data = [[Paragraph("Structure ID (bldg_id)", table_header_style), 
                     Paragraph("DDF Key", table_header_style), 
                     Paragraph("100-yr Depth (ft)", table_header_style),
                     Paragraph("Replacement Value ($)", table_header_style), 
                     Paragraph("NACCS EAL ($/yr)", table_header_style),
                     Paragraph("Hazus EAL ($/yr)", table_header_style)]]
    for _, r in top_inund.iterrows():
        t_inund_data.append([
            Paragraph(str(r['bldg_id']), table_cell_style),
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{r['inundation_ft']:.1f}", table_cell_right_style),
            Paragraph(f"${r['structure_val']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['naccs_eal']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['hazus_eal']:,.0f}", table_cell_right_style)
        ])
    
    table_inund = Table(t_inund_data, colWidths=[110, 60, 70, 100, 100, 100])
    table_inund.setStyle(table_style)
    story.append(table_inund)
    
    story.append(Spacer(1, 15))
    
    story.append(Paragraph("<b>Category B: Top Structures Sorted by Mean Expected Annual Loss (EAL)</b>", bold_body_style))
    story.append(Spacer(1, 4))
    
    top_val = merged.nlargest(5, "naccs_eal")[
        ["ddf_key", "structure_val", "inundation_ft", "naccs_eal", "hazus_eal"]
    ].reset_index()
    
    t_val_data = [[Paragraph("Structure ID (bldg_id)", table_header_style), 
                   Paragraph("DDF Key", table_header_style), 
                   Paragraph("100-yr Depth (ft)", table_header_style),
                   Paragraph("Replacement Value ($)", table_header_style), 
                   Paragraph("NACCS EAL ($/yr)", table_header_style),
                   Paragraph("Hazus EAL ($/yr)", table_header_style)]]
    for _, r in top_val.iterrows():
        t_val_data.append([
            Paragraph(str(r['bldg_id']), table_cell_style),
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{r['inundation_ft']:.1f}", table_cell_right_style),
            Paragraph(f"${r['structure_val']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['naccs_eal']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['hazus_eal']:,.0f}", table_cell_right_style)
        ])
    
    table_val = Table(t_val_data, colWidths=[110, 60, 70, 100, 100, 100])
    table_val.setStyle(table_style)
    story.append(table_val)

    story.append(PageBreak())

    # ==========================================
    # PAGE 3: DATA HEALTH CHECK (QA)
    # ==========================================
    story.append(Paragraph("4. Data Health Check QA & Flagging Summary", h1_style))
    qa_text = (
        "QA health checks ensure structural parameter ranges are physical before running the Monte Carlo propagation engine. "
        "Anomalous values like missing story heights or low structure replacement values are flagged to preserve "
        "auditable outputs for Phase 3 risk analysis."
    )
    story.append(Paragraph(qa_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 3
    if chart_paths.get("chart3") and Path(chart_paths["chart3"]).exists():
        story.append(Image(str(chart_paths["chart3"]), width=450, height=253))
        story.append(Paragraph("<b>Figure 3:</b> Counts of structural anomalies flagged in the HGAC building inventory.", caption_style))
    else:
        story.append(Paragraph("<b>[Chart 3: Generation Omitted / Failed]</b>", caption_style))
    story.append(Spacer(1, 12))

    # Add Table 3: QA Summary
    if flags_summary is not None and not flags_summary.empty:
        story.append(Paragraph("<b>Table 3:</b> QA flagging check counts and ratios", bold_body_style))
        t3_data = [[Paragraph("QA Data Integrity Check", table_header_style), 
                    Paragraph("Flagged Structures", table_header_style), 
                    Paragraph("Ratio (%)", table_header_style)]]
        for _, r in flags_summary.iterrows():
            t3_data.append([
                Paragraph(r['check'], table_cell_style),
                Paragraph(f"{int(r['n_flagged']):,}", table_cell_right_style),
                Paragraph(f"{r['pct']}%", table_cell_right_style)
            ])
        
        table3 = Table(t3_data, colWidths=[232, 150, 150])
        table3.setStyle(table_style)
        story.append(table3)
        story.append(Spacer(1, 15))

    story.append(PageBreak())

    # ==========================================
    # CENSUS TRACT RISK RANKING
    # ==========================================
    if tract_stats is not None and not tract_stats.empty:
        story.append(Paragraph("5. Census Tract Expected Annual Loss (EAL) Ranking Summary", h1_style))
        tract_text = (
            "Census tracts provide useful administrative boundaries for targeting flood mitigation resources. "
            "The table below lists the top 10 census tracts in the study area, ranked by total Expected Annual Loss (EAL). "
            "Ranks, total building counts, flooded structures, and comparative Hazus estimates are aggregated from the underlying building points."
        )
        story.append(Paragraph(tract_text, body_style))
        story.append(Spacer(1, 10))
        
        t_tract_data = [[Paragraph("Rank", table_header_style),
                         Paragraph("Tract Name", table_header_style),
                         Paragraph("GEOID", table_header_style),
                         Paragraph("Structures", table_header_style),
                         Paragraph("Flooded", table_header_style),
                         Paragraph("NACCS Mean EAL ($M)", table_header_style),
                         Paragraph("Hazus Mean EAL ($M)", table_header_style)]]
        
        top_10_tracts = tract_stats.head(10)
        for _, r in top_10_tracts.iterrows():
            t_tract_data.append([
                Paragraph(str(int(r['rank'])), table_cell_style),
                Paragraph(str(r['NAMELSAD']), table_cell_style),
                Paragraph(str(r['GEOID']), table_cell_style),
                Paragraph(f"{int(r['n']):,}", table_cell_right_style),
                Paragraph(f"{int(r['flooded']):,}", table_cell_right_style),
                Paragraph(f"${r['total_naccs']/1e6:.4f}", table_cell_right_style),
                Paragraph(f"${r['total_hazus']/1e6:.4f}", table_cell_right_style)
            ])
        
        table_tract = Table(t_tract_data, colWidths=[40, 110, 80, 70, 60, 90, 82])
        table_tract.setStyle(table_style)
        story.append(table_tract)
        story.append(Spacer(1, 15))
        story.append(PageBreak())

    # ==========================================
    # PAGE 4: SPATIAL MAP OF EAL DIFFERENCES
    # ==========================================
    story.append(Paragraph("6. Spatial Analysis of Expected Annual Loss Differences", h1_style))
    map_text = (
        "Below is a georeferenced spatial difference map displaying where the two models disagree. "
        "Structures are colored by the EAL Difference (NACCS Mean EAL - Hazus Mean EAL). "
        "Red points indicate areas where NACCS estimates higher average annual damage, while blue points "
        "highlight areas where Hazus yields a larger estimate. Dry structures are shown in light gray."
    )
    story.append(Paragraph(map_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 4 (Spatial Map)
    if chart_paths.get("chart4") and Path(chart_paths["chart4"]).exists():
        story.append(Image(str(chart_paths["chart4"]), width=450, height=338))
        story.append(Paragraph("<b>Figure 4:</b> Georeferenced map of structural EAL discrepancies between NACCS and Hazus.", caption_style))
    else:
        story.append(Paragraph("<b>[Chart 4: Generation Omitted / Failed]</b>", caption_style))
    story.append(Spacer(1, 15))

    disclaimer_text = (
        "<i>Disclaimer: Phase 3 incorporates Monte Carlo uncertainty propagation (1000 SOWs) for FFE and structure values. "
        "Total Expected Annual Loss (EAL) represents integrated damages across return periods. Reports show simulated "
        "uncertainty bounds.</i>"
    )
    story.append(Paragraph(disclaimer_text, body_style))

    doc.build(story)

def create_pdf_report(ensemble_df: pd.DataFrame,
                      base_df: gpd.GeoDataFrame,
                      flags_summary: pd.DataFrame | None,
                      output_pdf_path: Path,
                      tract_stats: pd.DataFrame | None = None) -> None:
    """Main function to generate plots and compile the Phase 3 PDF report."""
    output_dir = output_pdf_path.parent
    temp_dir = output_dir / "temp_charts"
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Generate temp chart images
    print("[report_pdf] Generating data visualization charts...")
    chart_paths = generate_charts(ensemble_df, base_df, flags_summary, temp_dir)
    
    # 2. Build PDF report
    print(f"[report_pdf] Compiling PDF report -> {output_pdf_path}")
    current_pdf_path = output_pdf_path
    counter = 1
    while True:
        try:
            build_pdf_report(ensemble_df, base_df, flags_summary, current_pdf_path, chart_paths, tract_stats=tract_stats)
            print(f"[report_pdf] Successfully compiled PDF report -> {current_pdf_path}")
            break
        except PermissionError:
            current_pdf_path = output_pdf_path.with_name(f"{output_pdf_path.stem}_new{counter}.pdf")
            print(f"[report_pdf] WARNING: Permission denied writing to previous path. "
                  f"Attempting to write to alternative path: {current_pdf_path}")
            counter += 1
            if counter > 20:
                raise
    
    # 3. Clean up temp chart files
    print("[report_pdf] Cleaning up temporary chart image files...")
    for img_path in chart_paths.values():
        if img_path and Path(img_path).exists():
            try:
                os.remove(img_path)
            except Exception as e:
                print(f"[report_pdf] Warning: failed to delete temp file {img_path}: {e}")
    if temp_dir.exists():
        try:
            os.rmdir(temp_dir)
        except Exception as e:
            print(f"[report_pdf] Warning: failed to delete temp directory {temp_dir}: {e}")
    print("[report_pdf] PDF report generation completed successfully.")

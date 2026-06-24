"""
report_pdf.py
=============
Generate premium PDF report with data visualization charts for the Phase 1 pipeline.
Uses matplotlib/seaborn for plotting, and reportlab for document building.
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

import ddf as ddf_mod


def generate_charts(damaged: gpd.GeoDataFrame,
                    flags_summary: pd.DataFrame | None,
                    output_dir: Path) -> dict[str, Path]:
    """
    Generate matplotlib charts and save them in the output directory.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    chart_paths = {}

    # Set style for all charts
    sns.set_theme(style="whitegrid")
    
    # 1. Total Damage by Archetype (grouped bar plot: NACCS vs Hazus)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    by_key = damaged.groupby("ddf_key").agg(
        NACCS=("damage_usd", "sum"),
        Hazus=("damage_usd_hazus", "sum")
    ).reset_index()
    by_key_melted = by_key.melt(id_vars="ddf_key", var_name="Model", value_name="Damage_USD")
    by_key_melted["Damage_Millions"] = by_key_melted["Damage_USD"] / 1e6
    by_key_melted = by_key_melted.sort_values(["ddf_key", "Model"])
    
    sns.barplot(
        data=by_key_melted, 
        x="Damage_Millions", 
        y="ddf_key", 
        hue="Model", 
        palette={"NACCS": "#2b6cb0", "Hazus": "#ed8936"}, 
        ax=ax
    )
    ax.set_xlabel("Total Damage ($ Millions)", fontsize=11, fontweight='bold')
    ax.set_ylabel("Archetype (DDF Key)", fontsize=11, fontweight='bold')
    ax.set_title("Total Deterministic Damage: NACCS vs. Hazus", fontsize=13, fontweight='bold', pad=15)
    ax.legend(title="Model")
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    chart1_path = output_dir / "temp_chart1.png"
    plt.savefig(chart1_path, bbox_inches='tight', dpi=150)
    plt.close(fig)
    chart_paths["chart1"] = chart1_path

    # 2. Damage Fraction vs Inundation Depth (theoretical comparison curves)
    fig, ax = plt.subplots(figsize=(8.5, 4.5), dpi=150)
    
    # Plot theoretical DDF curves (NACCS solid, Hazus dashed)
    x_plot = np.linspace(0, 15, 100)
    colors_map = {"1SNB": "#2b6cb0", "1SWB": "#319795", "2SNB": "#38a169", "2SWB": "#e53e3e"}
    
    # Draw NACCS curves
    naccs_curves = ddf_mod._get_curves()
    for key, (depths, fracs) in naccs_curves.items():
        if key in colors_map:
            y_plot = np.interp(x_plot, depths, fracs)
            ax.plot(x_plot, y_plot, label=f"{key} NACCS", color=colors_map[key], lw=2.0, linestyle="-")
            
    # Draw Hazus curves
    hazus_curves = ddf_mod._get_hazus_curves()
    for key, (depths, fracs) in hazus_curves.items():
        if key in colors_map:
            y_plot = np.interp(x_plot, depths, fracs)
            ax.plot(x_plot, y_plot, label=f"{key} Hazus", color=colors_map[key], lw=2.0, linestyle="--")

    ax.set_xlabel("Inundation Depth (Feet)", fontsize=11, fontweight='bold')
    ax.set_ylabel("Damage Fraction (0.0 to 1.0)", fontsize=11, fontweight='bold')
    ax.set_title("DDF Curve Comparison: NACCS (Solid) vs. Hazus (Dashed)", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 1.05)
    ax.legend(title="Archetype & Curves", bbox_to_anchor=(1.02, 1), loc='upper left')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    chart2_path = output_dir / "temp_chart2.png"
    plt.savefig(chart2_path, bbox_inches='tight', dpi=150)
    plt.close(fig)
    chart_paths["chart2"] = chart2_path

    # 3. Data Health Check Flags (horizontal bar plot)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=150)
    if flags_summary is not None and not flags_summary.empty:
        # Filter out the ANY flag row for details
        individual_flags = flags_summary[flags_summary["check"] != "ANY flag"].copy()
        sns.barplot(data=individual_flags, x="n_flagged", y="check", hue="check", palette="magma", legend=False, ax=ax)
        ax.set_xlabel("Number of Flagged Structures", fontsize=11, fontweight='bold')
        ax.set_ylabel("QA Health Check", fontsize=11, fontweight='bold')
        ax.set_title("NSI Structure Inventory QA Flags", fontsize=13, fontweight='bold', pad=15)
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

    # 4. Spatial Map of Affected Areas (georeferenced plot with Harris County boundary)
    fig, ax = plt.subplots(figsize=(8, 6), dpi=150)
    
    # Target CRS: Analysis UTM Zone 15N (EPSG:32615) for correct proportions
    plot_crs = "EPSG:32615"
    
    # Filter to flooded structures (which is a small subset) and sample dry structures
    flooded_raw = damaged[damaged["inundation_ft"] > 0]
    dry_raw = damaged[damaged["inundation_ft"] <= 0]
    if len(dry_raw) > 20000:
        dry_sample_raw = dry_raw.sample(n=20000, random_state=42)
    else:
        dry_sample_raw = dry_raw
        
    # Project ONLY the subset of structures we are plotting
    flooded_proj = flooded_raw.to_crs(plot_crs)
    dry_proj = dry_sample_raw.to_crs(plot_crs)
    
    # Try to load local Harris County boundary to avoid heavy network requests & memory usage
    harris_boundary_path = Path(__file__).parent.parent / "data" / "harris_boundary.geojson"
    try:
        if harris_boundary_path.exists():
            harris_boundary = gpd.read_file(harris_boundary_path).to_crs(plot_crs)
        else:
            # Fallback to downloading
            counties_df = gpd.read_file("https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_county_20m.zip")
            harris_boundary = counties_df[counties_df["GEOID"] == "48201"].to_crs(plot_crs)
    except Exception:
        harris_boundary = None
        
    # Plot background context
    if harris_boundary is not None and not harris_boundary.empty:
        # Crop the viewport to the extent of Harris County plus a small buffer
        minx, miny, maxx, maxy = harris_boundary.total_bounds
        dx, dy = (maxx - minx) * 0.15, (maxy - miny) * 0.15
        ax.set_xlim(minx - dx, maxx + dx)
        ax.set_ylim(miny - dy, maxy + dy)
        
        harris_boundary.plot(ax=ax, facecolor="#f1f5f9", edgecolor="#475569", linewidth=1.0, zorder=2, label="Harris County")
    
    # Plot all dry structures as a light gray layer
    if not dry_proj.empty:
        dry_proj.plot(ax=ax, color="#cbd5e1", markersize=0.15, alpha=0.35, zorder=3, label="Dry Structures")
    
    # Plot flooded structures color-coded by depth
    if not flooded_proj.empty:
        from matplotlib.colors import LinearSegmentedColormap
        blues_cmap = LinearSegmentedColormap.from_list("VibrantBlues", ["#539ed6", "#2b6cb0", "#0f2c59"])
        flooded_proj.plot(
            ax=ax,
            column="inundation_ft",
            cmap=blues_cmap,
            markersize=1.2,
            alpha=0.8,
            zorder=4,
            legend=True,
            legend_kwds={"label": "Inundation Depth (Feet)", "orientation": "horizontal", "pad": 0.08},
        )
    
    ax.set_title("Spatial Distribution of Flooded Structures\nin Harris County (Houston, TX)", fontsize=13, fontweight='bold', pad=15)
    ax.set_axis_off()
    plt.tight_layout()
    chart4_path = output_dir / "temp_chart4.png"
    plt.savefig(chart4_path, bbox_inches='tight', dpi=150)
    plt.close(fig)
    chart_paths["chart4"] = chart4_path

    return chart_paths


def build_pdf_report(damaged: gpd.GeoDataFrame,
                      flags_summary: pd.DataFrame | None,
                      output_pdf_path: Path,
                      chart_paths: dict[str, Path]) -> None:
    """
    Compile report tables, text, and charts into a multi-page PDF using ReportLab.
    """
    # 1. Page template & sizes
    # Letter is 612 x 792 points. Margins are 40pt. Printable width = 532pt.
    doc = SimpleDocTemplate(
        str(output_pdf_path),
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=40,
        bottomMargin=40
    )

    # 2. Setup typography & styles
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
        'TableCellRight', parent=table_cell_style, alignment=2 # Right align
    )

    table_style = TableStyle([
        ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#1a365d')), # Dark blue header
        ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
        ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
        ('BOTTOMPADDING', (0, 0), (-1, 0), 6),
        ('TOPPADDING', (0, 0), (-1, 0), 6),
        ('BOTTOMPADDING', (0, 1), (-1, -1), 4),
        ('TOPPADDING', (0, 1), (-1, -1), 4),
        ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.HexColor('#f7fafc'), colors.white]),
        ('GRID', (0, 0), (-1, -1), 0.5, colors.HexColor('#e2e8f0')), # Light grey borders
    ])

    story = []

    # ==========================================
    # PAGE 1: TITLE & EXECUTIVE SUMMARY
    # ==========================================
    story.append(Paragraph("Phase 1 — Deterministic Flood Damage Analysis", title_style))
    story.append(Paragraph(
        "<b>Case Study Area:</b> Harris County, Houston, TX<br/>"
        "<b>Hazard Model:</b> Hurricane Harvey PRIMo Hindcast (single-event reconstruction)<br/>"
        "<b>Methodology:</b> Deterministic point-damage mapping (Phase 1 Baseline)<br/>"
        "<b>Report Generated:</b> June 2026", body_style
    ))
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Executive Summary & Key Results", h1_style))
    n = len(damaged)
    wet = damaged["inundation_ft"] > 0
    n_wet = int(wet.sum())
    total = damaged["damage_usd"].sum()
    mean_wet = damaged.loc[wet, "damage_usd"].mean() if n_wet else 0.0

    total_hazus = damaged["damage_usd_hazus"].sum()
    mean_wet_hazus = damaged.loc[wet, "damage_usd_hazus"].mean() if n_wet else 0.0
    diff = total - total_hazus
    pct_diff = (diff / total_hazus * 100) if total_hazus else 0.0

    exec_summary_text = (
        f"This report outlines the baseline deterministic flood damage results for Single-Family Residential "
        f"structures in Harris County, comparing two widely used depth-damage models: the USACE NACCS "
        f"(North Atlantic Coast Comprehensive Study) and FEMA's Hazus Flood Model.<br/><br/>"
        f"A total of <b>{n:,}</b> structures were evaluated, with <b>{n_wet:,}</b> structures "
        f"(<b>{100*n_wet/n:.1f}%</b>) sustaining an inundation level greater than 0 feet inside the structure.<br/>"
        f"• <b>Total NACCS Damage:</b> <b>${total:,.0f}</b> (Average of <b>${mean_wet:,.0f}</b> per flooded structure)<br/>"
        f"• <b>Total Hazus Damage:</b> <b>${total_hazus:,.0f}</b> (Average of <b>${mean_wet_hazus:,.0f}</b> per flooded structure)<br/>"
        f"• <b>Model Difference:</b> NACCS damage estimate is higher by <b>${diff:,.0f} ({pct_diff:+.1f}%)</b> than Hazus."
    )
    story.append(Paragraph(exec_summary_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 1
    story.append(Image(str(chart_paths["chart1"]), width=450, height=253))
    story.append(Paragraph("<b>Figure 1:</b> Comparison of total deterministic damage by archetype (NACCS vs. Hazus).", caption_style))
    story.append(Spacer(1, 8))

    # Add Table 1: Archetypes
    story.append(Paragraph("<b>Table 1:</b> Summary of damages by structural archetype", bold_body_style))
    by_key = (damaged.groupby("ddf_key")
              .agg(n=("damage_usd", "size"),
                   flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                   total_naccs=("damage_usd", "sum"),
                   total_hazus=("damage_usd_hazus", "sum"))
              .reset_index()
              .sort_values("total_naccs", ascending=False))
    
    t1_data = [[Paragraph("DDF Archetype Key", table_header_style), 
                Paragraph("Structures", table_header_style), 
                Paragraph("Flooded", table_header_style), 
                Paragraph("NACCS ($)", table_header_style),
                Paragraph("Hazus ($)", table_header_style),
                Paragraph("Difference ($)", table_header_style)]]
    for _, r in by_key.iterrows():
        d_usd = r['total_naccs'] - r['total_hazus']
        t1_data.append([
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{int(r['n']):,}", table_cell_right_style),
            Paragraph(f"{int(r['flooded']):,}", table_cell_right_style),
            Paragraph(f"${r['total_naccs']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['total_hazus']:,.0f}", table_cell_right_style),
            Paragraph(f"${d_usd:,.0f}", table_cell_right_style)
        ])
    
    table1 = Table(t1_data, colWidths=[100, 75, 75, 95, 95, 92])
    table1.setStyle(table_style)
    story.append(table1)

    story.append(PageBreak())

    # ==========================================
    # PAGE 2: INUNDATION VS DAMAGE & TOP STRUCTURES
    # ==========================================
    story.append(Paragraph("2. Depth-Damage Curve Comparison", h1_style))
    depth_text = (
        "The chart below compares the theoretical depth-damage function (DDF) curves for USACE NACCS "
        "(solid lines) and FEMA Hazus (dashed lines) across the four residential archetypes. "
        "NACCS curves incorporate more recent coastal survey data and generally estimate higher damage percentages "
        "for mid-to-high flood depths compared to the standard riverine FIA curves used by Hazus."
    )
    story.append(Paragraph(depth_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 2
    story.append(Image(str(chart_paths["chart2"]), width=450, height=238))
    story.append(Paragraph("<b>Figure 2:</b> Comparison of NACCS (solid) vs. Hazus (dashed) depth-damage functions.", caption_style))
    story.append(Spacer(1, 12))

    story.append(Paragraph("3. Top 5 Most-Damaged Structures (NACCS vs. Hazus)", h1_style))
    top = damaged.nlargest(5, "damage_usd")[
        ["fd_id", "ddf_key", "inundation_ft", "val_struct", "damage_usd", "damage_usd_hazus"]
    ]
    t2_data = [[Paragraph("Structure ID", table_header_style), 
                Paragraph("DDF Key", table_header_style), 
                Paragraph("Inundation (ft)", table_header_style), 
                Paragraph("Value ($)", table_header_style), 
                Paragraph("NACCS ($)", table_header_style),
                Paragraph("Hazus ($)", table_header_style)]]
    for _, r in top.iterrows():
        t2_data.append([
            Paragraph(str(r['fd_id']), table_cell_style),
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{r['inundation_ft']:.1f}", table_cell_right_style),
            Paragraph(f"${r['val_struct']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['damage_usd']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['damage_usd_hazus']:,.0f}", table_cell_right_style)
        ])
    
    table2 = Table(t2_data, colWidths=[90, 70, 90, 90, 95, 95])
    table2.setStyle(table_style)
    story.append(table2)

    story.append(PageBreak())

    # ==========================================
    # PAGE 3: DATA HEALTH CHECK (QA)
    # ==========================================
    story.append(Paragraph("4. Data Health Check QA & Flagging Summary", h1_style))
    qa_text = (
        "Structure datasets like the National Structure Inventory (NSI) contain data-quality limitations. "
        "To ensure transparency and auditable results, the pipeline runs a non-destructive data health check "
        "that flags anomalies (such as missing/suspicious foundation heights, null structure values, or "
        "unsupported foundation codes) for review. Flagged records are calculated with a warning flag, rather "
        "than silently discarded."
    )
    story.append(Paragraph(qa_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 3
    story.append(Image(str(chart_paths["chart3"]), width=450, height=253))
    story.append(Paragraph("<b>Figure 3:</b> Count of data anomalies flagged in the structure inventory.", caption_style))
    story.append(Spacer(1, 12))

    # Add Table 3: QA Summary
    if flags_summary is not None and not flags_summary.empty:
        story.append(Paragraph("<b>Table 2:</b> QA flagging check counts and ratios", bold_body_style))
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
    # PAGE 4: SPATIAL MAP OF AFFECTED AREAS
    # ==========================================
    story.append(Paragraph("5. Spatial Analysis of Affected Areas", h1_style))
    map_text = (
        "Below is a spatial visualization mapping the locations of single-family residential structures "
        "across the study area. Structures that remained dry are shown in light gray, while flooded structures "
        "are highlighted in blue. The intensity of the blue color corresponds to the sampled first-floor inundation "
        "depth, helping identify local clusters and hotspots of severe flooding."
    )
    story.append(Paragraph(map_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 4 (Spatial Map)
    story.append(Image(str(chart_paths["chart4"]), width=450, height=338))
    story.append(Paragraph("<b>Figure 4:</b> Georeferenced map of residential structures and flood inundation depths.", caption_style))
    story.append(Spacer(1, 15))

    disclaimer_text = (
        "<i>Disclaimer: Phase 1 is a purely deterministic baseline model and does not account for uncertainty in "
        "flood depths, first-floor elevations, or structure values. DDF curves are representative USACE NACCS "
        "Most Likely curves. Resulting damages are central estimates.</i>"
    )
    story.append(Paragraph(disclaimer_text, body_style))

    # 3. Build document
    doc.build(story)


def create_pdf_report(damaged: gpd.GeoDataFrame,
                      flags_summary: pd.DataFrame | None,
                      output_pdf_path: Path) -> None:
    """
    Main function called to generate charts, build the ReportLab PDF, and clean up temp files.
    """
    output_dir = output_pdf_path.parent
    temp_dir = output_dir / "temp_charts"
    temp_dir.mkdir(parents=True, exist_ok=True)
    
    # 1. Generate temp chart images
    print("[report_pdf] Generating data visualization charts...")
    chart_paths = generate_charts(damaged, flags_summary, temp_dir)
    
    # 2. Build PDF report using ReportLab
    print(f"[report_pdf] Compiling PDF report -> {output_pdf_path}")
    current_pdf_path = output_pdf_path
    counter = 1
    while True:
        try:
            build_pdf_report(damaged, flags_summary, current_pdf_path, chart_paths)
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
        if img_path.exists():
            os.remove(img_path)
    if temp_dir.exists():
        os.rmdir(temp_dir)
    print("[report_pdf] PDF report generation completed successfully.")

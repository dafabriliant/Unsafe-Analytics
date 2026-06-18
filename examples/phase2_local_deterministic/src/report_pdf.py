"""
report_pdf.py
=============
Generate premium PDF report with data visualization charts for the Phase 2 pipeline.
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
    
    # 1. Total Damage by Archetype (horizontal bar plot)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=300)
    by_key = (damaged.groupby("ddf_key")["damage_usd"].sum() / 1e6).reset_index()
    by_key.columns = ["Archetype", "Damage_Millions"]
    by_key = by_key.sort_values("Damage_Millions", ascending=False)
    
    sns.barplot(data=by_key, x="Damage_Millions", y="Archetype", hue="Archetype", palette="viridis", legend=False, ax=ax)
    ax.set_xlabel("Total Damage ($ Millions)", fontsize=11, fontweight='bold')
    ax.set_ylabel("Archetype (DDF Key)", fontsize=11, fontweight='bold')
    ax.set_title("Total Deterministic Damage by Archetype", fontsize=13, fontweight='bold', pad=15)
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    chart1_path = output_dir / "temp_chart1.png"
    plt.savefig(chart1_path, bbox_inches='tight', dpi=300)
    plt.close(fig)
    chart_paths["chart1"] = chart1_path

    # 2. Damage Fraction vs Inundation Depth (scatter plot + theoretical DDF curves)
    fig, ax = plt.subplots(figsize=(8.5, 4.5), dpi=300)
    
    # Scatter points of actual structures (flooded only)
    flooded = damaged[damaged["inundation_ft"] > 0]
    unique_keys = flooded["ddf_key"].unique() if not flooded.empty else []
    
    if not flooded.empty:
        # Sample down to max 1,000 points to keep plot readable and file size small
        sample_size = min(len(flooded), 1000)
        sampled = flooded.sample(n=sample_size, random_state=42)
        sns.scatterplot(
            data=sampled, x="inundation_ft", y="damage_frac",
            hue="ddf_key", alpha=0.5, edgecolor="none", s=25, ax=ax,
            palette="tab10"
        )

    # Plot theoretical DDF curves for the archetypes present in the dataset
    x_plot = np.linspace(0, 15, 100)
    curves = ddf_mod._get_curves()
    
    # Select unique colors dynamically
    color_cycle = plt.rcParams['axes.prop_cycle'].by_key()['color']
    for idx, key in enumerate(unique_keys):
        if key in curves:
            depths, fracs = curves[key]
            y_plot = np.interp(x_plot, depths, fracs)
            color = color_cycle[idx % len(color_cycle)]
            ax.plot(x_plot, y_plot, label=f"{key} DDF Curve", color=color, lw=2.5, linestyle="--")

    ax.set_xlabel("Inundation Depth (Feet)", fontsize=11, fontweight='bold')
    ax.set_ylabel("Damage Fraction (0.0 to 1.0)", fontsize=11, fontweight='bold')
    ax.set_title("Damage Fraction vs. Inundation Depth by Archetype", fontsize=13, fontweight='bold', pad=15)
    ax.set_xlim(0, 15)
    ax.set_ylim(0, 1.05)
    ax.legend(title="Archetype & Curves", bbox_to_anchor=(1.02, 1), loc='upper left')
    ax.spines['top'].set_visible(False)
    ax.spines['right'].set_visible(False)
    plt.tight_layout()
    chart2_path = output_dir / "temp_chart2.png"
    plt.savefig(chart2_path, bbox_inches='tight', dpi=300)
    plt.close(fig)
    chart_paths["chart2"] = chart2_path

    # 3. Data Health Check Flags (horizontal bar plot)
    fig, ax = plt.subplots(figsize=(8, 4.5), dpi=300)
    if flags_summary is not None and not flags_summary.empty:
        # Filter out the ANY flag row for details
        individual_flags = flags_summary[flags_summary["check"] != "ANY flag"].copy()
        sns.barplot(data=individual_flags, x="n_flagged", y="check", hue="check", palette="magma", legend=False, ax=ax)
        ax.set_xlabel("Number of Flagged Structures", fontsize=11, fontweight='bold')
        ax.set_ylabel("QA Health Check", fontsize=11, fontweight='bold')
        ax.set_title("HGAC Local Inventory QA Flags", fontsize=13, fontweight='bold', pad=15)
        ax.spines['top'].set_visible(False)
        ax.spines['right'].set_visible(False)
        plt.tight_layout()
    else:
        ax.text(0.5, 0.5, "No QA Flags Found", ha='center', va='center', fontsize=14)
        ax.set_axis_off()
    chart3_path = output_dir / "temp_chart3.png"
    plt.savefig(chart3_path, bbox_inches='tight', dpi=300)
    plt.close(fig)
    chart_paths["chart3"] = chart3_path

    # 4. Spatial Map of Affected Areas (georeferenced plot with Harris County boundary)
    fig, ax = plt.subplots(figsize=(8, 6), dpi=300)
    
    # Target CRS: Analysis UTM Zone 15N (EPSG:32615) for correct proportions
    plot_crs = "EPSG:32615"
    
    # Filter to flooded structures (which is a small subset) and dry structures
    flooded_raw = damaged[damaged["inundation_ft"] > 0]
    dry_raw = damaged[damaged["inundation_ft"] <= 0]
    
    # Project ONLY the subset of structures we are plotting
    flooded_proj = flooded_raw.to_crs(plot_crs)
    dry_proj = dry_raw.to_crs(plot_crs)
    
    # Try to load local Harris County boundary to avoid heavy network requests & memory usage
    harris_boundary_path = Path(__file__).parent.parent.parent / "phase1_deterministic" / "data" / "harris_boundary.geojson"
    try:
        if harris_boundary_path.exists():
            harris_boundary = gpd.read_file(harris_boundary_path).to_crs(plot_crs)
            neighbors = None
        else:
            # Fallback to downloading
            counties_df = gpd.read_file("https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_county_20m.zip")
            harris_boundary = counties_df[counties_df["GEOID"] == "48201"].to_crs(plot_crs)
            neighbors = counties_df[counties_df["STATEFP"] == "48"].to_crs(plot_crs)
    except Exception:
        harris_boundary = None
        neighbors = None
        
    # Plot background context
    if harris_boundary is not None and not harris_boundary.empty:
        minx, miny, maxx, maxy = harris_boundary.total_bounds
        dx, dy = (maxx - minx) * 0.15, (maxy - miny) * 0.15
        ax.set_xlim(minx - dx, maxx + dx)
        ax.set_ylim(miny - dy, maxy + dy)
        
        if neighbors is not None and not neighbors.empty:
            neighbors.plot(ax=ax, facecolor="#f7fafc", edgecolor="#cbd5e0", linewidth=0.8, zorder=1)
        harris_boundary.plot(ax=ax, facecolor="#edf2f7", edgecolor="black", linewidth=1.8, zorder=2, label="Harris County")
    
    # Plot all dry structures as a light gray layer (rasterized to prevent memory crash)
    if not dry_proj.empty:
        dry_proj.plot(ax=ax, color="#a0aec0", markersize=0.2, alpha=0.4, zorder=3, label="Dry Structures", rasterized=True)
    
    # Plot flooded structures color-coded by depth (rasterized to prevent memory crash)
    if not flooded_proj.empty:
        flooded_proj.plot(
            ax=ax,
            column="inundation_ft",
            cmap="Blues",
            markersize=1.2,
            alpha=0.8,
            zorder=4,
            legend=True,
            legend_kwds={"label": "Inundation Depth (Feet)", "orientation": "horizontal", "pad": 0.08},
            rasterized=True
        )
    
    ax.set_title("Spatial Distribution of Flooded Structures\nin Harris County (Houston, TX)", fontsize=13, fontweight='bold', pad=15)
    ax.set_axis_off()
    plt.tight_layout()
    chart4_path = output_dir / "temp_chart4.png"
    plt.savefig(chart4_path, bbox_inches='tight', dpi=300)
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
    story.append(Paragraph("Phase 2 — HGAC Local Inventory Flood Damage Analysis", title_style))
    story.append(Paragraph(
        "<b>Case Study Area:</b> Harris County, Houston, TX<br/>"
        "<b>Hazard Model:</b> Hurricane Harvey PRIMo Hindcast (single-event reconstruction)<br/>"
        "<b>Methodology:</b> Local building inventory mapping + deterministic damage engine (Phase 2 Baseline)<br/>"
        "<b>Report Generated:</b> June 2026", body_style
    ))
    story.append(Spacer(1, 12))

    story.append(Paragraph("1. Executive Summary & Key Results", h1_style))
    n = len(damaged)
    wet = damaged["inundation_ft"] > 0
    n_wet = int(wet.sum())
    total = damaged["damage_usd"].sum()
    mean_wet = damaged.loc[wet, "damage_usd"].mean() if n_wet else 0.0

    exec_summary_text = (
        f"This report outlines the baseline deterministic flood damage results for the local Houston-Galveston "
        f"Area Council (HGAC) building inventory in Harris County. A total of <b>{n:,}</b> structures were evaluated. "
        f"Out of these, <b>{n_wet:,}</b> structures (<b>{100*n_wet/n:.1f}%</b>) sustained an inundation level greater than "
        f"0 feet above the inferred first-floor elevation. The total computed deterministic damage is <b>${total:,.0f}</b>, "
        f"with an average damage of <b>${mean_wet:,.0f}</b> per flooded structure."
    )
    story.append(Paragraph(exec_summary_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 1
    story.append(Image(str(chart_paths["chart1"]), width=450, height=253))
    story.append(Paragraph("<b>Figure 1:</b> Distribution of total deterministic damage by archetype.", caption_style))
    story.append(Spacer(1, 8))

    # Add Table 1: Archetypes
    story.append(Paragraph("<b>Table 1:</b> Summary of damages by structural archetype", bold_body_style))
    by_key = (damaged.groupby("ddf_key")
              .agg(n=("damage_usd", "size"),
                   flooded=("inundation_ft", lambda s: int((s > 0).sum())),
                   total_usd=("damage_usd", "sum"))
              .reset_index()
              .sort_values("total_usd", ascending=False))
    
    t1_data = [[Paragraph("DDF Archetype Key", table_header_style), 
                Paragraph("Structures", table_header_style), 
                Paragraph("Flooded", table_header_style), 
                Paragraph("Total Damage ($)", table_header_style)]]
    for _, r in by_key.iterrows():
        t1_data.append([
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{int(r['n']):,}", table_cell_right_style),
            Paragraph(f"{int(r['flooded']):,}", table_cell_right_style),
            Paragraph(f"${r['total_usd']:,.0f}", table_cell_right_style)
        ])
    
    table1 = Table(t1_data, colWidths=[130, 100, 100, 130])
    table1.setStyle(table_style)
    story.append(table1)

    story.append(PageBreak())

    # ==========================================
    # PAGE 2: INUNDATION VS DAMAGE & TOP STRUCTURES
    # ==========================================
    story.append(Paragraph("2. Inundation Depth vs. Computed Damage Fraction", h1_style))
    depth_text = (
        "Deterministic damage lookup maps the structure's modeled first-floor inundation depth (flood depth minus "
        "first-floor elevation) to a damage percentage using the USACE NACCS 'Most Likely' depth-damage curves. "
        "Below is a visualization of the relationship between inundation depth (ft) and damage fraction (0.0 to 1.0) "
        "for a representative sample of simulated structures, compared against the theoretical curves."
    )
    story.append(Paragraph(depth_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 2
    story.append(Image(str(chart_paths["chart2"]), width=450, height=238))
    story.append(Paragraph("<b>Figure 2:</b> Scatter plot of simulated structure damage fraction vs. inundation, compared to theoretical NACCS DDF curves.", caption_style))
    story.append(Spacer(1, 12))

    story.append(Paragraph("3. Top 5 Most-Damaged Structures", h1_style))
    top = damaged.nlargest(5, "damage_usd")[
        ["bldg_id", "ddf_key", "inundation_ft", "structure_val", "damage_usd"]
    ]
    t2_data = [[Paragraph("Structure ID (bldg_id)", table_header_style), 
                Paragraph("DDF Key", table_header_style), 
                Paragraph("Inundation Depth (ft)", table_header_style), 
                Paragraph("Replacement Value ($)", table_header_style), 
                Paragraph("Computed Damage ($)", table_header_style)]]
    for _, r in top.iterrows():
        t2_data.append([
            Paragraph(str(r['bldg_id']), table_cell_style),
            Paragraph(r['ddf_key'], table_cell_style),
            Paragraph(f"{r['inundation_ft']:.1f}", table_cell_right_style),
            Paragraph(f"${r['structure_val']:,.0f}", table_cell_right_style),
            Paragraph(f"${r['damage_usd']:,.0f}", table_cell_right_style)
        ])
    
    table2 = Table(t2_data, colWidths=[110, 80, 110, 110, 110])
    table2.setStyle(table_style)
    story.append(table2)

    story.append(PageBreak())

    # ==========================================
    # PAGE 3: DATA HEALTH CHECK (QA)
    # ==========================================
    story.append(Paragraph("4. Data Health Check QA & Flagging Summary", h1_style))
    qa_text = (
        "Local building inventories like HGAC present data-quality anomalies. "
        "The pipeline runs a non-destructive data health check that flags records for "
        "further inspection (e.g., missing or invalid stories, unmapped land-use classifications, "
        "or unusually low structure values). This ensures the audibility of findings before "
        "moving to Phase 3 ensemble modeling."
    )
    story.append(Paragraph(qa_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 3
    story.append(Image(str(chart_paths["chart3"]), width=450, height=253))
    story.append(Paragraph("<b>Figure 3:</b> Count of data anomalies flagged in the HGAC building inventory.", caption_style))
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
        "Below is a spatial map of HGAC building centroids. "
        "Structures that remained dry are shown in light gray, while flooded structures "
        "are highlighted in blue. The intensity of the blue corresponds to the inundation depth, "
        "highlighting clusters of high risk in the study area."
    )
    story.append(Paragraph(map_text, body_style))
    story.append(Spacer(1, 10))

    # Add Chart 4 (Spatial Map)
    story.append(Image(str(chart_paths["chart4"]), width=450, height=338))
    story.append(Paragraph("<b>Figure 4:</b> Georeferenced map of HGAC building locations and flood inundation depths.", caption_style))
    story.append(Spacer(1, 15))

    disclaimer_text = (
        "<i>Disclaimer: Phase 2 is a deterministic baseline model and does not account for uncertainty in "
        "flood depths, first-floor elevations, or structure values. DDF curves are representative USACE NACCS "
        "curves. Resulting damages are central estimates.</i>"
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
    try:
        print(f"[report_pdf] Compiling PDF report -> {output_pdf_path}")
        build_pdf_report(damaged, flags_summary, output_pdf_path, chart_paths)
    except PermissionError:
        fallback_pdf = output_pdf_path.parent / f"{output_pdf_path.stem}_fallback.pdf"
        print(f"[report_pdf] WARNING: Permission denied compiling PDF to {output_pdf_path} (likely open/locked).")
        print(f"[report_pdf] Compiling to fallback path -> {fallback_pdf}")
        build_pdf_report(damaged, flags_summary, fallback_pdf, chart_paths)
    
    # 3. Clean up temp chart files
    print("[report_pdf] Cleaning up temporary chart image files...")
    for img_path in chart_paths.values():
        if img_path.exists():
            os.remove(img_path)
    if temp_dir.exists():
        os.rmdir(temp_dir)
    print("[report_pdf] PDF report generation completed successfully.")

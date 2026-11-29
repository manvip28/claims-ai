"""Populates `E:/insurance-ai/data/` with 5 ready-to-upload PDF files for live demos & testing."""

from __future__ import annotations

import shutil
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT_DIR / "samples"
DATA_DIR = ROOT_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def build_dengue_icu_enhancement_pdf(out_path: Path) -> Path:
    base = getSampleStyleSheet()
    h1 = ParagraphStyle("H1", parent=base["Heading1"], fontName="Helvetica-Bold", fontSize=13, leading=17, textColor=colors.HexColor("#0F172A"))
    h2 = ParagraphStyle("H2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=10.5, leading=14, textColor=colors.HexColor("#1E293B"))
    body = ParagraphStyle("B", parent=base["Normal"], fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=colors.HexColor("#1F2937"))
    mono = ParagraphStyle("M", parent=base["Normal"], fontName="Courier-Oblique", fontSize=9.5, leading=13, textColor=colors.HexColor("#334155"))

    doc = SimpleDocTemplate(str(out_path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    story = []

    # Page 1: Interim Enhancement Request & Clinical Summary
    story.append(Paragraph("LIFELINE METRO MULTISPECIALITY HOSPITAL — INTERIM ENHANCEMENT REQUEST", h1))
    story.append(
        Paragraph(
            "<b>Patient Name:</b> Vikram Kulkarni &nbsp;&nbsp;|&nbsp;&nbsp; <b>Age/Sex:</b> 44 / Male &nbsp;&nbsp;|&nbsp;&nbsp; <b>UHID:</b> LMH-2026-91204<br/>"
            "<b>Policy ID:</b> POL_GOLD_5L (Sum Insured ₹5,00,000) &nbsp;&nbsp;|&nbsp;&nbsp; <b>Initial Pre-Auth Approved Reserve:</b> ₹45,000<br/>"
            "<b>Admission Date:</b> 2026-11-23 &nbsp;&nbsp;|&nbsp;&nbsp; <b>Current Status:</b> Day 4 Inpatient (2 Days ICU + 2 Days Single Private Ward)<br/>"
            "<b>Primary Diagnosis:</b> Severe Dengue with Thrombocytopenia &amp; Warning Signs (<b>ICD-10: A91</b>)",
            body,
        )
    )
    story.append(Paragraph("CLINICAL JUSTIFICATION FOR ICU SHIFT & COST ENHANCEMENT", h2))
    story.append(
        Paragraph(
            "25-Nov-2026 — Dr. P. Deshpande (Internal Medicine):<br/>"
            "Acute high-grade fever x 3 days prior to admission. No chronic PED (No HTN/DM).<br/>"
            "On Day 2, platelet count dropped sharply to 18,000/cumm with hypotension (BP 88/56 mmHg), requiring 48-hour ICU "
            "monitoring and 2 units Single Donor Platelets (SDP). Stabilized and shifted to Single Private Ward on 26-Nov-2026.",
            mono,
        )
    )
    story.append(PageBreak())

    # Page 2: Lab Proof (NS1 Positive + Platelet Trend)
    story.append(Paragraph("DIAGNOSTIC LAB REPORTS — SEROLOGY & HEMATOLOGY", h1))
    story.append(Paragraph("1. DENGUE NS1 ANTIGEN (ELISA): <b>POSITIVE (Reactive — 4.8 Index)</b> [23-Nov-2026]", body))
    story.append(Paragraph("2. SERIAL PLATELET COUNT TREND: 23-Nov: 72,000/cumm → 25-Nov: <b>18,000/cumm (CRITICAL LOW)</b> → 26-Nov: 64,000/cumm.", body))
    story.append(PageBreak())

    # Page 3: Interim Itemized Running Bill
    story.append(Paragraph("INTERIM ITEMIZED RUNNING HOSPITAL BILL (DAY 1 TO DAY 4)", h1))
    rows = [
        ["Line ID", "Item Description", "Date", "Qty", "Rate (₹)", "Amount (₹)"],
        ["D01", "INTENSIVE CARE UNIT (ICU) BED & NURSING", "24-25 Nov", "2", "14000", "28000"],
        ["D02", "SINGLE PRIVATE A/C ROOM RENT", "23 & 26 Nov", "2", "5000", "10000"],
        ["D03", "CRITICAL CARE PHYSICIAN & INTENSIVIST VISITS", "23-26 Nov", "4", "3500", "14000"],
        ["D04", "SINGLE DONOR PLATELETS (SDP) + CROSS-MATCH (MRP)", "25-Nov", "2", "13500", "27000"],
        ["D05", "IV FLUIDS, ANTIPYRETICS & ICU PHARMACY (MRP)", "23-26 Nov", "1", "19500", "19500"],
        ["D06", "DENGUE NS1 ELISA + SERIAL CBC + LFT PANEL", "23-26 Nov", "1", "6800", "6800"],
        ["D07", "PULSE OXIMETER / BEDSIDE MONITOR CHRG", "24-25 Nov", "2", "1500", "3000"],
        ["D08", "GLV STER + PPE KIT + NEB KIT CONSUMABLES", "24-25 Nov", "1", "4800", "4800"],
        ["D09", "ADMN KIT + ATTNDT DIET + MRD REG CHRG", "23-Nov", "1", "3300", "3300"],
        ["D10", "MISC ICU SUNDRY WARD CHRG", "25-Nov", "1", "3500", "3500"],
    ]
    tbl = Table(rows, colWidths=[18 * mm, 76 * mm, 24 * mm, 16 * mm, 22 * mm, 24 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("<b>INTERIM RUNNING BILL TOTAL: ₹1,19,900.00</b> (Enhancement Requested over ₹45,000 Reserve)", h2))
    doc.build(story)
    return out_path


def populate_data_folder() -> None:
    copies = [
        ("packet1_appendectomy_final.pdf", "01_tpa_discharge_appendectomy_room_upgrade.pdf"),
        ("packet2_cholecystitis_missing_usg.pdf", "02_tpa_preauth_cholecystitis_missing_docs.pdf"),
        ("packet3_cataract_ped_senior.pdf", "03_tpa_discharge_cataract_senior_ped.pdf"),
        ("sample_customer_policy_gold_5l.pdf", "05_customer_policy_suraksha_gold_5l_traps.pdf"),
    ]
    for src_name, dst_name in copies:
        src = SAMPLES_DIR / src_name
        dst = DATA_DIR / dst_name
        if src.exists():
            shutil.copy2(src, dst)
            print(f"Copied: {dst}")

    dengue_pdf = build_dengue_icu_enhancement_pdf(DATA_DIR / "04_tpa_enhancement_dengue_icu_stay.pdf")
    print(f"Generated: {dengue_pdf} ({dengue_pdf.stat().st_size:,} bytes)")


if __name__ == "__main__":
    populate_data_folder()

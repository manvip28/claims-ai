"""Generates 4 realistic multi-page PDF documents into `E:/insurance-ai/samples/`:
1. `packet1_appendectomy_final.pdf` (6 pages: Discharge Summary, Lab+USG, OT Notes, 2-page Itemized Bill)
2. `packet2_cholecystitis_missing_usg.pdf` (4 pages: Pre-Auth Form, Clinical Notes, Cost Estimate — missing USG & Clip MRP sticker)
3. `packet3_cataract_ped_senior.pdf` (4 pages: Clinical Notes w/ HTN x 5 yrs & 18-mo vision blur, Daycare Discharge, Cataract Bill)
4. `sample_customer_policy_gold_5l.pdf` (4 pages: Retail Health Policy Schedule & Fine-Print Wordings for Customer Option 1)
"""

from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT_DIR = Path(__file__).resolve().parent.parent
SAMPLES_DIR = ROOT_DIR / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


def _styles():
    base = getSampleStyleSheet()
    h1 = ParagraphStyle(
        "HospHeader",
        parent=base["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=colors.HexColor("#0F172A"),
        spaceAfter=4,
    )
    h2 = ParagraphStyle(
        "SectionTitle",
        parent=base["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=colors.HexColor("#1E293B"),
        spaceBefore=8,
        spaceAfter=4,
    )
    body = ParagraphStyle(
        "BodyClean",
        parent=base["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13.5,
        textColor=colors.HexColor("#1F2937"),
    )
    mono = ParagraphStyle(
        "NoteScript",
        parent=base["Normal"],
        fontName="Courier-Oblique",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#334155"),
    )
    return h1, h2, body, mono


def _bill_table(rows: list[list[str]]) -> Table:
    tbl = Table(rows, colWidths=[18 * mm, 76 * mm, 24 * mm, 16 * mm, 22 * mm, 24 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#F1F5F9")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tbl


def build_packet_1() -> Path:
    out = SAMPLES_DIR / "packet1_appendectomy_final.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    h1, h2, body, mono = _styles()
    story = []

    # Page 1: Discharge Summary
    story.append(Paragraph("LIFELINE METRO MULTISPECIALITY HOSPITAL, MUMBAI", h1))
    story.append(Paragraph("DEPARTMENT OF GENERAL & LAPAROSCOPIC SURGERY — DISCHARGE SUMMARY", h2))
    story.append(
        Paragraph(
            "<b>Patient Name:</b> Rohan Mehta &nbsp;&nbsp;|&nbsp;&nbsp; <b>Age/Sex:</b> 38 / Male &nbsp;&nbsp;|&nbsp;&nbsp; <b>UHID:</b> LMH-2026-88412<br/>"
            "<b>Policy ID:</b> POL_GOLD_5L (Suraksha Health Gold ₹5,00,000) &nbsp;&nbsp;|&nbsp;&nbsp; <b>Pre-Auth Approved Reserve:</b> ₹65,000<br/>"
            "<b>Date of Admission:</b> 2026-11-24 09:15 &nbsp;&nbsp;|&nbsp;&nbsp; <b>Date of Discharge:</b> 2026-11-27 11:00 (LOS: 3 Days)<br/>"
            "<b>Room Category Occupied:</b> Deluxe Single View Room (₹10,000 / Day)",
            body,
        )
    )
    story.append(Paragraph("FINAL DIAGNOSIS & CLINICAL CODING", h2))
    story.append(Paragraph("Primary Diagnosis: <b>Acute Uncomplicated Appendicitis (ICD-10: K35.80)</b><br/>Procedure Performed: Emergency Laparoscopic Appendectomy under General Anesthesia.", body))
    story.append(Paragraph("PRESENTING COMPLAINTS & CLINICAL COURSE", h2))
    story.append(
        Paragraph(
            "38-year-old male presented to ER with acute right iliac fossa pain, nausea, and low-grade fever since 24 hours. "
            "No past history of diabetes, hypertension, or prior abdominal surgeries. Pre-operative CBC showed leukocytosis "
            "and USG Abdomen confirmed inflamed non-compressible appendix (9.8 mm). Patient underwent uneventful 3-port "
            "laparoscopic appendectomy on 2026-11-24 and is discharged in stable afebrile condition.",
            body,
        )
    )
    story.append(PageBreak())

    # Page 2: ER / Doctor Clinical Progress Notes
    story.append(Paragraph("EMERGENCY ROOM & INDOOR CLINICAL CASE PAPERS", h1))
    story.append(
        Paragraph(
            "24-Nov-2026 09:20 AM — ER Consultation Note (Dr. A. Kulkarni, MS):<br/>"
            "C/o sudden onset periumbilical pain shifting to RIF x 1 day (24 hrs). Reboud tenderness +ve at McBurney's point.<br/>"
            "Past Medical Hx: Nil significant. No HTN / No DM / No CAD.<br/>"
            "Plan: Admit for Urgent Laparoscopic Appendectomy. Send STAT CBC, RFT, USG Whole Abdomen.",
            mono,
        )
    )
    story.append(PageBreak())

    # Page 3: Diagnostic Lab & Radiology Reports
    story.append(Paragraph("DIAGNOSTIC LABORATORY & RADIOLOGY REPORTS", h1))
    story.append(Paragraph("1. HEMATOLOGY — COMPLETE BLOOD COUNT (CBC) [24-Nov-2026]", h2))
    story.append(Paragraph("Hemoglobin: 14.1 g/dL | <b>Total WBC Count: 14,600 /cumm (HIGH)</b> | Neutrophils: 84% | Platelets: 2,45,000 /cumm.", body))
    story.append(Paragraph("2. ULTRASONOGRAPHY (USG) WHOLE ABDOMEN [24-Nov-2026]", h2))
    story.append(
        Paragraph(
            "Findings: Blind-ending tubular, non-compressible, aperistaltic structure in Right Iliac Fossa measuring <b>9.8 mm</b> "
            "in diameter with peri-appendiceal fat stranding. Liver, gallbladder, kidneys normal.<br/>"
            "<b>IMPRESSION: Features diagnostic of Acute Appendicitis.</b> (Signed: Dr. N. Deshmukh, MD Radiology)",
            body,
        )
    )
    story.append(PageBreak())

    # Page 4: Operative & Anesthesia Notes
    story.append(Paragraph("OPERATIVE & ANESTHESIA RECORD [24-Nov-2026]", h1))
    story.append(
        Paragraph(
            "<b>Surgeon:</b> Dr. A. Kulkarni &nbsp;&nbsp;|&nbsp;&nbsp; <b>Anesthetist:</b> Dr. S. Menon &nbsp;&nbsp;|&nbsp;&nbsp; <b>Anesthesia:</b> General<br/>"
            "<b>Procedure:</b> 3-Port Laparoscopic Appendectomy.<br/>"
            "<b>Intra-Op Findings:</b> Acutely inflamed turgid retrocecal appendix without perforation. Mesoappendix divided, "
            "base secured with standard endoloops, specimen retrieved and sent for histopathology. No mesh or prosthetic implant used.",
            body,
        )
    )
    story.append(PageBreak())

    # Page 5 & 6: Itemized Final Hospital Bill (with Room Upgrade, IRDAI Lists I-IV, Duplicate CBC, Unbundled Pulse Ox, SOC Excess, Amber Misc)
    story.append(Paragraph("FINAL ITEMIZED HOSPITAL & CONSUMABLES BILL (PART 1 OF 2)", h1))
    rows_p5 = [
        ["Line ID", "Item Description (Hospital Billing Code)", "Date", "Qty", "Rate (₹)", "Amount (₹)"],
        ["L01", "DELUXE SINGLE VIEW ROOM RENT", "24-27 Nov", "3", "10000", "30000"],
        ["L02", "SURGEON FEE - LAP APPENDECTOMY", "24-Nov", "1", "45000", "45000"],
        ["L03", "ANESTHETIST PROFESSIONAL FEE", "24-Nov", "1", "15000", "15000"],
        ["L04", "OPERATION THEATRE (OT) LAP MAJOR CHRG", "24-Nov", "1", "22000", "22000"],
        ["L05", "SURGEON DAILY VISIT CONSULTATION", "24-27 Nov", "3", "2000", "6000"],
        ["L06", "USG WHOLE ABDOMEN EMERGENCY", "24-Nov", "1", "4500", "4500"],
        ["L07", "COMPLETE BLOOD COUNT (CBC) STAT", "24-Nov", "1", "800", "800"],
        ["L08", "COMPLETE BLOOD COUNT (CBC) STAT", "24-Nov", "1", "800", "800"],
        ["L09", "PULSE OXIMETER / BEDSIDE MONITOR CHRG", "24-27 Nov", "3", "1000", "3000"],
    ]
    story.append(_bill_table(rows_p5))
    story.append(PageBreak())

    story.append(Paragraph("FINAL ITEMIZED HOSPITAL & CONSUMABLES BILL (PART 2 OF 2)", h1))
    rows_p6 = [
        ["Line ID", "Item Description (Hospital Billing Code)", "Date", "Qty", "Rate (₹)", "Amount (₹)"],
        ["L10", "IV ANTIBIOTICS, ANALGESICS & OT PHARMACY (MRP)", "24-27 Nov", "1", "24000", "24000"],
        ["L11", "GLV STER 7.5 SURGICAL GLOVES BOX", "24-Nov", "8", "300", "2400"],
        ["L12", "NEB KIT ADLT + N95 PPE KIT", "25-Nov", "2", "1900", "3800"],
        ["L13", "ADMN KIT / PATIENT WELCOME TOILETRIES", "24-Nov", "1", "2200", "2200"],
        ["L14", "ATTNDT DIET & VISITOR PASS CHARGES", "24-27 Nov", "1", "1600", "1600"],
        ["L15", "GAUZE SWAB STERILE + SURG BLADE NO.15", "24-Nov", "1", "2400", "2400"],
        ["L16", "MRD/REG CHRG & ALC SWAB PREP PADS", "24-Nov", "1", "1600", "1600"],
        ["L17", "MISC WARD RECOVERY SUNDRY CHRG", "26-Nov", "1", "4000", "4000"],
    ]
    story.append(_bill_table(rows_p6))
    story.append(Spacer(1, 6 * mm))
    story.append(Paragraph("<b>GROSS FINAL BILLED TOTAL: ₹1,71,100.00</b>", h2))

    doc.build(story)
    return out


def build_packet_2() -> Path:
    out = SAMPLES_DIR / "packet2_cholecystitis_missing_usg.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    h1, h2, body, mono = _styles()
    story = []

    story.append(Paragraph("LIFELINE METRO MULTISPECIALITY HOSPITAL — CASHLESS PRE-AUTH PACKET", h1))
    story.append(
        Paragraph(
            "<b>Patient Name:</b> Priya Nair &nbsp;&nbsp;|&nbsp;&nbsp; <b>Age/Sex:</b> 29 / Female &nbsp;&nbsp;|&nbsp;&nbsp; <b>UHID:</b> LMH-2026-90104<br/>"
            "<b>Policy ID:</b> POL_CARE_5L_FLEX &nbsp;&nbsp;|&nbsp;&nbsp; <b>Planned Admission:</b> 2026-11-28 to 2026-11-30 (2 Days)<br/>"
            "<b>Room Requested:</b> Single Private Room (₹7,000 / Day)<br/>"
            "<b>Provisional Diagnosis:</b> Acute Calculous Cholecystitis (ICD-10: K81.0)<br/>"
            "<b>Proposed Surgery:</b> Laparoscopic Cholecystectomy",
            body,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("OUTPATIENT SURGICAL CONSULTATION NOTE", h1))
    story.append(
        Paragraph(
            "26-Nov-2026 — Dr. R. Sharma (GI Surgery):<br/>"
            "29F with right hypochondriac pain radiating to right shoulder after fatty meals since 10 days.<br/>"
            "Patient states external clinic USG Abdomen showed multiple gallbladder calculi with wall edema "
            "<b>(NOTE: External USG report & blood LFT panel NOT brought by patient — to be collected later)</b>.<br/>"
            "Plan: Schedule Laparoscopic Cholecystectomy with Titanium Clip Applier.",
            mono,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("ITEMIZED SURGICAL COST ESTIMATE & PROVISIONAL BILL", h1))
    rows = [
        ["Line ID", "Item Description", "Date", "Qty", "Rate (₹)", "Amount (₹)"],
        ["P01", "SINGLE PRIVATE ROOM RENT", "Est 2d", "2", "7000", "14000"],
        ["P02", "SURGEON & ANESTHETIST FEE (LAP CHOLE)", "Est", "1", "38000", "38000"],
        ["P03", "OPERATION THEATRE CHARGES", "Est", "1", "18000", "18000"],
        ["P04", "TITANIUM ENDO-CLIP IMPLANT CARTRIDGE (NO STICKER ATTACHED)", "Est", "1", "14000", "14000"],
        ["P05", "IV FLUIDS & PERI-OP MEDICINES", "Est", "1", "6500", "6500"],
        ["P06", "GLV STER + PPE KIT CONSUMABLES", "Est", "1", "2200", "2200"],
    ]
    story.append(_bill_table(rows))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("<b>TOTAL ESTIMATED COST: ₹92,700.00</b> (Attachments missing: USG Abdomen report, LFT report, Implant MRP invoice/sticker)", body))
    story.append(PageBreak())

    story.append(Paragraph("ATTACHMENT CHECKLIST SHEET — HOSPITAL TPA DESK", h1))
    story.append(Paragraph("1. Pre-Auth Request Form: ATTACHED<br/>2. USG Whole Abdomen Report: <b>NOT ATTACHED (Pending from patient)</b><br/>3. Titanium Clip MRP Invoice / Pouch Sticker: <b>NOT ATTACHED</b>", body))

    doc.build(story)
    return out


def build_packet_3() -> Path:
    out = SAMPLES_DIR / "packet3_cataract_ped_senior.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm)
    h1, h2, body, mono = _styles()
    story = []

    story.append(Paragraph("SUNRISE CARE SUPER SPECIALITY HOSPITAL — OPHTHALMOLOGY CLINICAL NOTES", h1))
    story.append(
        Paragraph(
            "<b>Patient Name:</b> Suresh Iyer (66 / Male) &nbsp;&nbsp;|&nbsp;&nbsp; <b>Policy ID:</b> POL_SENIOR_5L (Inception: 2025-09-15 — 14 Months Tenure)<br/><br/>"
            "26-Nov-2026 — Ophthalmologist Consultation Note:<br/>"
            "<b>Chief Complaint: Painless progressive blurring of vision in Right Eye (RE) since 18 months.</b><br/>"
            "<b>Past Medical History: k/c/o HTN x 5 yrs (on Tab Telmisartan 40mg OD), Type-2 DM x 4 yrs.</b><br/>"
            "Slit Lamp Exam RE: Grade III Nuclear Sclerotic Senile Cataract. Advised Right Eye Phacoemulsification with Hydrophobic Foldable IOL.",
            mono,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("DAYCARE DISCHARGE SUMMARY & A-SCAN BIOMETRY REPORT", h1))
    story.append(
        Paragraph(
            "<b>Admission Date:</b> 2026-11-27 08:00 &nbsp;&nbsp;|&nbsp;&nbsp; <b>Discharge Date:</b> 2026-11-27 17:30 (Daycare — 1 Day)<br/>"
            "<b>Room Category:</b> Single Daycare Recovery Suite (₹4,500 / Day)<br/>"
            "<b>Final Diagnosis:</b> Right Eye Senile Nuclear Cataract (<b>ICD-10: H25.9</b>)<br/>"
            "<b>A-Scan Biometry:</b> Axial Length RE 23.42 mm, Calculated IOL Power +21.0 D. Original Alcon AcrySof IOL MRP Sticker (#SN-99281) verified.",
            body,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("FINAL ITEMIZED DAYCARE CATARACT BILL", h1))
    rows = [
        ["Line ID", "Item Description", "Date", "Qty", "Rate (₹)", "Amount (₹)"],
        ["C01", "DAYCARE SINGLE ROOM CHARGES", "27-Nov", "1", "4500", "4500"],
        ["C02", "SURGEON & OT PHACOEMULSIFICATION PACKAGE", "27-Nov", "1", "44000", "44000"],
        ["C03", "HYDROPHOBIC FOLDABLE IOL IMPLANT (MRP STICKER ATTACHED)", "27-Nov", "1", "16000", "16000"],
        ["C04", "A-SCAN BIOMETRY DIAGNOSTIC CHARGE", "27-Nov", "1", "1800", "1800"],
        ["C05", "OPHTHALMIC EYE DROPS & PHARMACY", "27-Nov", "1", "1400", "1400"],
        ["C06", "MRD REGISTRATION & SURGICAL DRAPE/GAUZE", "27-Nov", "1", "1500", "1500"],
    ]
    story.append(_bill_table(rows))
    story.append(Spacer(1, 5 * mm))
    story.append(Paragraph("<b>GROSS BILLED TOTAL: ₹69,200.00</b>", h2))
    story.append(PageBreak())

    story.append(Paragraph("IMPLANT INVOICE & BARCODE CERTIFICATE", h1))
    story.append(Paragraph("Hydrophobic Aspheric Intraocular Lens +21.0D | Batch #AC-2026-88 | Verified MRP: ₹16,000.00", body))

    doc.build(story)
    return out


def build_sample_customer_policy() -> Path:
    out = SAMPLES_DIR / "sample_customer_policy_gold_5l.pdf"
    doc = SimpleDocTemplate(str(out), pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=16 * mm, bottomMargin=16 * mm)
    h1, h2, body, _ = _styles()
    story = []

    story.append(Paragraph("BHARAT GENERAL INSURANCE CO. LTD. — RETAIL POLICY SCHEDULE", h1))
    story.append(Paragraph("Product Name: <b>Suraksha Health Gold Individual Policy</b> &nbsp;&nbsp;|&nbsp;&nbsp; Base Sum Insured: <b>₹5,00,000</b>", h2))
    story.append(
        Paragraph(
            "<b>First Policy Inception Date:</b> 2025-06-15 &nbsp;&nbsp;|&nbsp;&nbsp; <b>Active Policy Period:</b> 2026-06-15 to 2027-06-14<br/>"
            "<b>Optional Consumables Cover Rider (IRDAI List I):</b> <b>NOT OPTED (EXCLUDED)</b><br/>"
            "<b>Mandatory Metro Zone / Senior Co-Payment:</b> <b>15% Co-Payment on all admissible claims</b>",
            body,
        )
    )
    story.append(Paragraph("CLAUSE 2.1 — ROOM RENT ENTITLEMENT & PROPORTIONATE DEDUCTION TRAP", h2))
    story.append(
        Paragraph(
            "<b>Clause 2.1(a) Room Rent Cap:</b> Daily Room Rent is strictly capped at <b>1% of Base Sum Insured (₹5,000 per day)</b>, "
            "and Intensive Care Unit (ICU) charges are capped at <b>2% of Base Sum Insured (₹10,000 per day)</b>.<br/>"
            "<b>Clause 2.1(b) Proportionate Deduction:</b> If the Insured Person occupies a room with daily rent exceeding ₹5,000/day, "
            "all Associated Medical Expenses (Surgeon Fee, Anesthetist Fee, OT Charges, Consultant Visits, and Diagnostic Tests) "
            "shall be proportionately reduced in the ratio of Eligible Room Rent to Actual Room Rent. Only MRP Pharmacy and Implants are exempt.",
            body,
        )
    )
    story.append(PageBreak())

    story.append(Paragraph("CLAUSE 3.4 & CLAUSE 4 — DISEASE SUB-LIMITS & WAITING PERIODS", h1))
    story.append(
        Paragraph(
            "<b>Clause 3.4(a) Cataract Surgery Sub-Limit:</b> Maximum payable limit is capped at <b>₹40,000 per eye</b> inclusive of IOL lens.<br/>"
            "<b>Clause 3.4(b) Hernia Repair Sub-Limit:</b> Maximum payable limit is capped at <b>₹65,000</b> per hospitalization.<br/><br/>"
            "<b>Clause 4.1 Initial Waiting Period:</b> 30 days from first inception date (except accidents).<br/>"
            "<b>Clause 4.2 Specific Illness Waiting Period (24 Months / 730 Days):</b> Cataract, Hernia, Gallbladder/Kidney Stones, Joint Replacement.<br/>"
            "<b>Clause 4.3 Pre-Existing Diseases (36 Months / 1,095 Days):</b> All conditions existing within 36 months prior to 2025-06-15.<br/>"
            "<b>Clause 5.1 Non-Medical Consumables Exclusion:</b> Items in IRDAI Lists I, II, III, and IV (gloves, masks, PPE, nebuliser kits, admission fees) are excluded.",
            body,
        )
    )

    doc.build(story)
    return out


def generate_all() -> list[Path]:
    paths = [
        build_packet_1(),
        build_packet_2(),
        build_packet_3(),
        build_sample_customer_policy(),
    ]
    for p in paths:
        print(f"Generated: {p} ({p.stat().st_size:,} bytes)")
    return paths


if __name__ == "__main__":
    generate_all()

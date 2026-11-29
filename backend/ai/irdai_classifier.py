"""Stage 3: Batch IRDAI Non-Payable & Billing-Head Classifier (`gemini-decision-1`).

Classifies all extracted hospital billing rows (including cryptic shorthand like
`GLV STER 7.5`, `NEB KIT ADLT`, `ADMN KIT`, `MRD/REG CHRG`) in ONE ~200ms forward pass
using the Gemini Decisions API (`v1beta`), returning calibrated confidence per row.
Rows with `confidence < 0.80` or `bucket == 'other'` are flagged Amber for human review.
"""

from __future__ import annotations

import time

from backend.config import MODEL_IDS, call_with_retry, get_beta_client
from backend.engine.calculator import load_irdai_master, match_irdai_alias
from backend.schemas import ClassifiedLineItem, ExtractedLineItem, LineItemBucket

CHOICE_CRITERIA: dict[str, str] = {
    "irdai_list_1_optional": (
        "IRDAI List I Optional Consumables: surgical/exam gloves, face/N95 masks, PPE kits, "
        "nebulisation kits, abdominal belts/braces, thermometers, spirometers, shoe covers, caps."
    ),
    "irdai_list_2_room_subsumed": (
        "IRDAI List II Room-Subsumed: admission/welcome kits, toiletries, sanitizer, wipes, "
        "attendant diet/food/pass, housekeeping, laundry, linen, bio-waste, TV/mineral water."
    ),
    "irdai_list_3_procedure_subsumed": (
        "IRDAI List III Procedure-Subsumed: surgical gauze, cotton swabs, surgical/scalpel blades, "
        "micropore/surgical tape, OT drapes, betadine scrub, ECG electrodes, ultrasound gel."
    ),
    "irdai_list_4_treatment_subsumed": (
        "IRDAI List IV Treatment/Admin-Subsumed: registration/MRD/admission fees, TPA file/documentation "
        "fees, alcohol/spirit swabs, routine ward dressing/cannulation charges, glucometer strips."
    ),
    "payable_room_rent": (
        "Daily Hospital Ward / Single Room / Twin Sharing / Deluxe / Suite Room Rent or Nursing Room tariff."
    ),
    "payable_icu_rent": (
        "Intensive Care Unit (ICU / ICCU / NICU / HDU) daily bed & intensive nursing charges."
    ),
    "payable_associated_medical": (
        "Payable Associated Medical Charges subject to proportionate room deduction: Surgeon fee, "
        "Anesthetist fee, Operation Theatre (OT) charges, Doctor/Consultant visits, Lab/Pathology/USG/CT/X-Ray diagnostics, monitor charges."
    ),
    "payable_pharmacy_implant": (
        "Payable Pharmacy, IV Fluids, Antibiotics, Anaesthetic Drugs, Blood, Surgical Implants, "
        "Stents, Mesh, Intraocular Lens (IOL), Clip Appliers billed at MRP (exempt from proportionate room deduction)."
    ),
    "other": (
        "Vague, bundled miscellaneous, illegible, or unclassifiable hospital charges (e.g., MISC WARD CHRG, SUNDRY)."
    ),
}


def classify_line_items_batch(items: list[ExtractedLineItem]) -> tuple[list[ClassifiedLineItem], int]:
    """Classify up to 1,000 billing items in a single `gemini-decision-1` call."""
    if not items:
        return [], 0

    t0 = time.perf_counter()
    irdai_master = load_irdai_master()
    beta_client = get_beta_client()

    lines_summary = "\n".join(
        f"[{it.line_id}] desc='{it.raw_description}' qty={it.quantity} rate={it.unit_rate} total={it.total_amount}"
        for it in items
    )

    questions: dict[str, dict] = {}
    for it in items:
        q_key = f"item_{it.line_id}"
        questions[q_key] = {
            "type": "choice",
            "instructions": (
                f"Classify hospital bill row [{it.line_id}] '{it.raw_description}' "
                f"(rate ₹{it.unit_rate}, total ₹{it.total_amount}) into the exact IRDAI / TPA billing bucket."
            ),
            "criteria": CHOICE_CRITERIA,
        }

    decision = call_with_retry(
        lambda: beta_client.decisions.create(
            model=MODEL_IDS["decisions"],
            input=[
                {
                    "type": "text",
                    "text": (
                        "Indian TPA Itemized Hospital Bill Classification Context:\n"
                        f"{lines_summary}"
                    ),
                }
            ],
            questions=questions,
        )
    )

    classified: list[ClassifiedLineItem] = []
    for it in items:
        q_key = f"item_{it.line_id}"
        ans = decision.answers.get(q_key)
        raw_choice = str(getattr(ans, "choice", "other")) if ans is not None else "other"
        conf = float(getattr(ans, "confidence", 0.70)) if ans is not None else 0.70

        try:
            bucket = LineItemBucket(raw_choice)
        except ValueError:
            bucket = LineItemBucket.OTHER

        # Cross-verify against exact IRDAI alias dictionary for deterministic precision
        alias_bucket, matched_term = match_irdai_alias(it.raw_description, irdai_master)
        if alias_bucket is not None and bucket not in (
            LineItemBucket.PAYABLE_ROOM_RENT,
            LineItemBucket.PAYABLE_ICU_RENT,
        ):
            bucket = alias_bucket
            conf = max(conf, 0.94)

        # Vague miscellaneous charges always trigger Amber human review
        lower_desc = it.raw_description.lower()
        is_vague = any(w in lower_desc for w in ("misc", "sundry", "other chrg", "unclassified"))
        if is_vague:
            bucket = LineItemBucket.OTHER
            conf = min(conf, 0.58)

        needs_review = bool(conf < 0.80 or bucket == LineItemBucket.OTHER)

        classified.append(
            ClassifiedLineItem(
                **it.model_dump(),
                bucket=bucket,
                confidence=round(min(max(conf, 0.0), 1.0), 4),
                needs_human_review=needs_review,
                irdai_matched_term=matched_term,
            )
        )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    return classified, latency_ms

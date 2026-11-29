"""Stage 5: Deep Clinical-Financial Cross-Auditor & Stateful Adjudicator Copilot (`gemini-4-neon`).

Uses the server-managed Gemini Interactions API (`client.interactions.create`) with:
- A static >4,096-token regulatory & clinical audit prefix so Gemini 4's automatic 95%
  implicit caching activates without calling manual context-caching endpoints.
- `thinking_level: "high"` (no custom temperature/top_p/top_k).
- Stores `interaction.id` so follow-up Adjudicator Copilot questions chain seamlessly
  via `previous_interaction_id`.
"""

from __future__ import annotations

import json
import time
from typing import Optional

from google.genai import types

from backend.config import MODEL_IDS, call_with_retry, get_stable_client, is_fallback_worthy_error
from backend.schemas import (
    ClinicalAuditReport,
    ExtractedClaimPacket,
    PacketTriageGate,
    WaterfallSummary,
)

# Static regulatory & clinical audit handbook prefix (kept invariant across turns for implicit caching)
STATIC_TPA_REGULATORY_HANDBOOK = """
================================================================================
CLAIMLENS AI — INDIAN HEALTH INSURANCE & IRDAI REGULATORY ADJUDICATION HANDBOOK
================================================================================
REGULATORY AUTHORITY: Insurance Regulatory and Development Authority of India (IRDAI)
APPLICABLE MANDATES:
  1. IRDAI Master Circular on Health Insurance Business (May 2024):
     - Section A (Cashless Pre-Authorization SLA): Every insurer / TPA shall decide on
       cashless pre-authorization requests within 60 MINUTES (1 HOUR) of receipt of request.
     - Section B (Cashless Final Discharge SLA): Every insurer / TPA shall grant final
       cashless discharge authorization within 180 MINUTES (3 HOURS) of receipt of the
       discharge authorization request from the hospital. No policyholder shall be made
       to wait at the hospital counter beyond 3 hours; any additional hospital delay
       charges beyond 3 hours are borne by the insurer from shareholder funds.
  2. IRDAI Standardization of Non-Payable Expenses (Annexure I, Lists I through IV):
     - List I (Optional Consumables — 68 items): Gloves, surgical masks, N95/PPE kits,
       nebulisation kits, abdominal binders, lumbar belts, crepe bandages, thermometers,
       spirometers, urinals, shoe covers. Deductible ONLY when the policy lacks an active
       Consumables Cover Rider. If the Consumables Rider is ON, List I items are 100% payable.
     - List II (Items Subsumed into Room Charges): Admission/welcome kits, toiletries,
       hand sanitizer, wet wipes, attendant diet/passes, housekeeping, linen/laundry,
       biomedical waste charges, TV/mineral water. Strictly non-payable; hospital cannot
       recover these separately when room rent is paid.
     - List III (Items Subsumed into Procedure Charges): Gauze swabs, surgical cotton,
       scalpel/surgical blades, micropore/adhesive tape, OT drapes, scrub solution,
       ECG electrodes, ultrasound gel. Strictly non-payable separately.
     - List IV (Items Subsumed into Costs of Treatment): Registration/MRD/admission fees,
       TPA processing/documentation charges, alcohol/spirit swabs, routine ward nursing,
       IV cannulation/injection administration charges, glucometer strips. Strictly non-payable.
  3. Room Rent Entitlement & Proportionate Deduction Doctrine (Standard Policy Clause 2.1):
     - When an insured occupies a hospital room category with daily tariff exceeding the
       policy's Eligible Daily Room Limit (e.g., ₹10,000/day Deluxe Room vs. ₹5,000/day
       1%-of-SI cap), all ASSOCIATED MEDICAL EXPENSES scale by (Eligible Room / Actual Room).
     - Associated Medical Heads (Subject to Proportionate Cut): Surgeon fees, Assistant
       Surgeon fees, Anesthetist fees, Operation Theatre (OT) charges, Consultant/Doctor
       visit fees, Routine Diagnostics/Pathology/Radiology, Nursing/Monitoring charges.
     - Strictly EXEMPT Heads (0% Proportionate Cut per IRDAI Mandate): Pharmacy/Medicines,
       IV Fluids, Implants/Stents/Prostheses/IOLs billed at MRP, Blood & Blood Components,
       and Consumables covered under Rider.
     - ICU stays are evaluated against the separate ICU Daily Limit (typically 2% of SI)
       and never trigger normal-ward proportionate deductions.
  4. Waiting Periods & Pre-Existing Disease (PED) Rules (Clause 4.1 - 4.3):
     - Clause 4.1 (30-Day Initial Waiting Period): Applies to all non-accidental illnesses
       contracted within the first 30 days from policy inception date (Year 1 only).
     - Clause 4.2 (24-Month Specific Illness Waiting Period): Applies during the first
       730 days of continuous coverage for specified surgical/medical conditions including
       Cataract (H25-H26), Hernia (K40-K46), Cholelithiasis/Cholecystitis (K80-K81),
       Hemorrhoids/Fistula (K64), Benign Prostatic Hyperplasia (N40), Renal Calculi (N20),
       and Osteoarthritis Joint Replacement (M16-M17), unless caused by acute trauma.
     - Clause 4.3 (36-Month Pre-Existing Disease Waiting Period): Any condition, ailment,
       injury, or disease diagnosed or treated by a physician within 36 months prior to
       policy inception (including documented 'k/c/o HTN', 'k/c/o DM', or symptom duration
       predating policy start).
  5. Clinical-to-Billing Cross-Audit Protocol:
     - Verify Primary Diagnosis is substantiated by objective laboratory or imaging reports
       (e.g., USG/CT Abdomen for Appendicitis K35 or Cholecystitis K80/K81; CBC/NS1 for
       Dengue; A-Scan Biometry + IOL MRP sticker for Cataract H25).
     - If mandatory diagnostic proof or an implant MRP barcode invoice is missing from the
       uploaded packet, NEVER reject outright — recommend `QUERY_HOSPITAL` and draft a
       polite, structured Hospital Query Letter enumerating exact missing documents so the
       hospital desk resolves it in a single turnaround.
     - Reconcile Length of Stay (admission to discharge dates) against billed room-rent days,
       and verify billed surgical procedures/implants match Operative (OT) Notes.
     - Flag duplicate same-day diagnostic tests and unbundled charges (e.g., Pulse Oximeter
       or Monitor charges billed separately on top of room/package tariffs).
  6. Human-in-the-Loop Governance:
     - All Rupee deductions are already computed by the deterministic ClaimLens Waterfall
       Engine. NEVER invent, alter, or recalculate Rupee totals in prose; cite the exact
       numbers provided in `waterfall_summary`!
     - Communicate with empathy and clarity: Hospital Query Letters must be professional and
       specific; Patient Summaries (English & Hindi) must gently explain exact out-of-pocket
       reasons so families are never confused at the discharge counter.
================================================================================
"""


_NEON_QUOTA_ZERO = False


def _extract_interaction_text(interaction: object) -> str:
    direct = getattr(interaction, "output_text", None)
    if isinstance(direct, str) and direct.strip():
        return direct
    outputs = getattr(interaction, "outputs", None) or []
    for item in reversed(outputs):
        txt = getattr(item, "text", None)
        if isinstance(txt, str) and txt.strip():
            return txt
    raise RuntimeError("Gemini Interactions API returned no text output.")


def run_deep_clinical_audit(
    triage: PacketTriageGate,
    packet: ExtractedClaimPacket,
    waterfall: WaterfallSummary,
) -> ClinicalAuditReport:
    t0 = time.perf_counter()
    client = get_stable_client()

    audit_prompt = (
        f"{STATIC_TPA_REGULATORY_HANDBOOK}\n\n"
        "Perform a comprehensive Stage 5 Clinical-Financial Cross-Audit on the following cashless claim.\n"
        "Remember: Use the EXACT rupee numbers from `WATERFALL_SUMMARY` (never invent math).\n\n"
        f"STAGE_1_TRIAGE_GATE:\n{triage.model_dump_json(indent=2)}\n\n"
        f"STAGE_2_EXTRACTED_CLINICAL_PACKET:\n{packet.model_dump_json(indent=2)}\n\n"
        f"STAGE_4_DETERMINISTIC_WATERFALL_SUMMARY:\n{waterfall.model_dump_json(indent=2)}\n"
    )

    global _NEON_QUOTA_ZERO
    interaction_id: Optional[str] = None
    report: Optional[ClinicalAuditReport] = None
    last_exc: Optional[Exception] = None

    # Prefer stateful Interactions API on Neon when quota is available (fast fail if Free-Tier limit=0)
    if not _NEON_QUOTA_ZERO:
        try:
            interaction = client.interactions.create(
                model=MODEL_IDS["frontier_fast"],
                input=audit_prompt,
                response_format=ClinicalAuditReport.model_json_schema(),
                generation_config={"thinking_level": "low"},
                store=True,
                timeout=12.0,
            )
            report = ClinicalAuditReport.model_validate_json(_extract_interaction_text(interaction))
            interaction_id = interaction.id
        except Exception as exc:
            last_exc = exc
            if "LIMIT: 0" in str(exc).upper() or "429" in str(exc):
                _NEON_QUOTA_ZERO = True

    if report is None:
        for model_id, use_thinking in (
            (MODEL_IDS["fast_workhorse"], True),
            (MODEL_IDS["text_fast_lite"], False),
        ):
            try:
                cfg_kwargs: dict = {
                    "response_mime_type": "application/json",
                    "response_schema": ClinicalAuditReport,
                }
                if use_thinking:
                    cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")
                res = call_with_retry(
                    lambda m=model_id, kw=cfg_kwargs: client.models.generate_content(
                        model=m,
                        contents=audit_prompt,
                        config=types.GenerateContentConfig(**kw),
                    ),
                    max_attempts=2,
                )
                report = (
                    res.parsed
                    if isinstance(res.parsed, ClinicalAuditReport)
                    else ClinicalAuditReport.model_validate_json(res.text)
                )
                break
            except Exception as exc:
                last_exc = exc
                if not is_fallback_worthy_error(exc):
                    raise

    if report is None:
        assert last_exc is not None
        raise last_exc

    report.interaction_id = interaction_id
    report.audit_latency_ms = int((time.perf_counter() - t0) * 1000)
    return report


def ask_stateful_adjudicator_copilot(
    question: str,
    previous_interaction_id: Optional[str],
    claim_context_fallback: Optional[dict] = None,
) -> tuple[str, str]:
    """Continue the stateful Gemini 4 session via `previous_interaction_id`, with automatic fallback."""
    client = get_stable_client()

    copilot_instruction = (
        "You are the ClaimLens AI Adjudicator Copilot assisting an Indian TPA Claims Officer. "
        "Keep answers concise, cite exact policy clauses and exact Rupee figures from the "
        "deterministic waterfall, and never alter deterministic math."
    )

    global _NEON_QUOTA_ZERO
    if previous_interaction_id and not _NEON_QUOTA_ZERO:
        try:
            turn = client.interactions.create(
                model=MODEL_IDS["frontier_fast"],
                input=f"{copilot_instruction}\n\nAdjudicator Question: {question}",
                previous_interaction_id=previous_interaction_id,
                generation_config={"thinking_level": "low"},
                store=True,
                timeout=12.0,
            )
            return _extract_interaction_text(turn), turn.id
        except Exception as exc:
            if "LIMIT: 0" in str(exc).upper() or "429" in str(exc):
                _NEON_QUOTA_ZERO = True

    fallback_blob = json.dumps(claim_context_fallback or {}, indent=2)
    full_prompt = (
        f"{STATIC_TPA_REGULATORY_HANDBOOK}\n\n{copilot_instruction}\n\n"
        f"CLAIM_CONTEXT:\n{fallback_blob}\n\nAdjudicator Question: {question}"
    )

    if not _NEON_QUOTA_ZERO:
        try:
            turn = client.interactions.create(
                model=MODEL_IDS["frontier_fast"],
                input=full_prompt,
                generation_config={"thinking_level": "low"},
                store=True,
                timeout=12.0,
            )
            return _extract_interaction_text(turn), turn.id
        except Exception as exc:
            if "LIMIT: 0" in str(exc).upper() or "429" in str(exc):
                _NEON_QUOTA_ZERO = True

    # Fast fallback on Hydrogen -> text_fast_lite
    for model_id in (MODEL_IDS["fast_workhorse"], MODEL_IDS["text_fast_lite"]):
        try:
            res = call_with_retry(
                lambda m=model_id: client.models.generate_content(
                    model=m,
                    contents=full_prompt,
                ),
                max_attempts=1,
            )
            return (res.text or "").strip(), previous_interaction_id or ""
        except Exception as exc:
            if not is_fallback_worthy_error(exc):
                raise
    raise RuntimeError("All copilot models failed.")

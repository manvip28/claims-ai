"""Stage 2: Native Multimodal Clinical & Billing Extractor using `gemini-4-hydrogen`.

Replaces fragile legacy OCR pipelines. Directly ingests multi-page hospital PDFs
and returns strict `ExtractedClaimPacket` JSON including:
- Page-by-page document classification (`DOC_DISCHARGE`, `DOC_CLINICAL_NOTES`, `DOC_LAB_RADIOLOGY`, `DOC_BILL_SUMMARY`, etc.)
- Patient demographics, LOS, Ward vs. ICU days, Room Rent
- Primary & secondary diagnoses mapped to ICD-10 codes
- Every billing line item with `source_page` and normalized `box_2d` `[y_min, x_min, y_max, x_max]` (0..1000)
"""

from __future__ import annotations

import time
from pathlib import Path

from google.genai import types

from backend.config import MODEL_IDS, call_with_retry, get_stable_client, is_fallback_worthy_error
from backend.schemas import ExtractedClaimPacket

EXTRACTION_SYSTEM_INSTRUCTION = """You are a senior Indian TPA Clinical Coding & Hospital Billing Extractor.
Read the entire multi-page hospital PDF packet natively (including scanned tables, consultation notes, lab reports, operative notes, and itemized bills).

Rules:
1. Index every single PDF page in `page_index` (1-indexed) using exact `DocType` values.
2. Map all diagnoses accurately to standard ICD-10 codes (e.g., Acute Appendicitis -> K35.80, Acute Cholecystitis -> K81.0, Senile Cataract -> H25.9, Essential Hypertension -> I10).
3. Extract `symptom_onset_notes` and `past_medical_history_notes` verbatim when present (especially phrases like 'k/c/o HTN x 5 yrs' or 'since 18 months') along with `ped_evidence` (`page_number`, `box_2d`, `quoted_text`).
4. Extract EVERY individual billing line item from the itemized bill / cost estimate in order. Do NOT merge or skip rows, and do NOT deduplicate repeated rows (our deterministic audit engine checks duplicate billing).
5. Populate `standardized_key` whenever a line item matches one of these canonical network tariff keys:
   - `USG_ABDOMEN` (Ultrasound / USG Abdomen)
   - `CBC` (Complete Blood Count / Hemogram)
   - `PULSE_OXIMETER` (Pulse Oximeter / SpO2 Monitor charge)
   - `MONITOR_CHRG` (Cardiac / Bedside Monitor charge)
   - `WARD_DRESSING` (Routine ward dressing charge)
   - `SURGEON_LAP_APPENDECTOMY` (Surgeon fee for Laparoscopic Appendectomy)
   - `OT_LAP_MAJOR` (Operation Theatre charges for Laparoscopic surgery)
   - `PHACO_CATARACT_PKG` (Phacoemulsification cataract package)
   - `BIOMETRY_SCAN` (A-Scan Biometry)
   Otherwise leave `standardized_key` null.
6. Provide accurate normalized 2D bounding boxes `box_2d` as `[y_min, x_min, y_max, x_max]` with integer coordinates in `0..1000` (`[0, 0]` = top-left of that page).
"""


def extract_multimodal_claim_packet(
    pdf_path: Path,
    default_policy_id: str = "POL_GOLD_5L",
    default_hospital_id: str = "APOLLO_METRO_01",
) -> ExtractedClaimPacket:
    t0 = time.perf_counter()
    client = get_stable_client()
    pdf_bytes = pdf_path.read_bytes()

    # Note: Zero temperature/top_p/top_k passed per Gemini 4 Hackathon guardrails
    def _call_model(model_id: str, use_thinking: bool = True):
        cfg_kwargs: dict = {
            "system_instruction": EXTRACTION_SYSTEM_INSTRUCTION,
            "response_mime_type": "application/json",
            "response_schema": ExtractedClaimPacket,
        }
        if use_thinking:
            cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")
        return client.models.generate_content(
            model=model_id,
            contents=[
                types.Part.from_bytes(data=pdf_bytes, mime_type="application/pdf"),
                (
                    f"Extract the complete structured clinical & billing packet. "
                    f"If policy_id or hospital_id is not explicitly printed, default to "
                    f"policy_id='{default_policy_id}' and hospital_id='{default_hospital_id}'."
                ),
            ],
            config=types.GenerateContentConfig(**cfg_kwargs),
        )

    response = None
    fallback_chain = [
        (MODEL_IDS["fast_workhorse"], True, 2),
        (MODEL_IDS["frontier_fast"], True, 1),
        (MODEL_IDS["text_fast_lite"], False, 2),
    ]
    last_exc: Exception | None = None
    for model_id, use_thinking, attempts in fallback_chain:
        try:
            response = call_with_retry(
                lambda m=model_id, th=use_thinking: _call_model(m, th),
                max_attempts=attempts,
            )
            break
        except Exception as exc:
            last_exc = exc
            if not is_fallback_worthy_error(exc):
                raise
    if response is None:
        assert last_exc is not None
        raise last_exc

    if response.parsed is not None and isinstance(response.parsed, ExtractedClaimPacket):
        packet = response.parsed
    else:
        packet = ExtractedClaimPacket.model_validate_json(response.text)

    packet.policy_id = default_policy_id or packet.policy_id
    packet.hospital_id = default_hospital_id or packet.hospital_id
    packet.extraction_latency_ms = int((time.perf_counter() - t0) * 1000)
    return packet

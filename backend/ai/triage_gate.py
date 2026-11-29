"""Stage 1: Fast Multimodal Packet Triage Gate using Gemini Decision 1 (`v1beta`).

Evaluates document completeness (`noul`), PED/waiting-period risk (`score`),
and workflow routing (`choice`, with explicit `other` catch-all key) in a single
150-250ms forward pass with zero output tokens.
"""

from __future__ import annotations

import base64
import time
from pathlib import Path

from backend.config import MODEL_IDS, call_with_retry, get_beta_client
from backend.schemas import DecisionBinaryAnswer, PacketTriageGate


def _pdf_to_inline_input(pdf_path: Path) -> dict:
    raw_bytes = pdf_path.read_bytes()
    b64 = base64.b64encode(raw_bytes).decode("ascii")
    return {
        "type": "document",
        "mime_type": "application/pdf",
        "data": b64,
    }


def _extract_binary(ans_obj: object) -> DecisionBinaryAnswer:
    prob = float(getattr(ans_obj, "noul", getattr(ans_obj, "probability", 0.5)))
    conf = float(getattr(ans_obj, "confidence", 0.85))
    return DecisionBinaryAnswer(
        probability_yes=round(min(max(prob, 0.0), 1.0), 4),
        confidence=round(min(max(conf, 0.0), 1.0), 4),
    )


def run_multimodal_triage_gate(pdf_path: Path, claim_stage: str = "final_discharge") -> PacketTriageGate:
    t0 = time.perf_counter()
    beta_client = get_beta_client()

    decision = call_with_retry(
        lambda: beta_client.decisions.create(
            model=MODEL_IDS["decisions"],
            input=[
                _pdf_to_inline_input(pdf_path),
                {
                    "type": "text",
                    "text": (
                        f"Evaluate this Indian health insurance cashless claim packet for TPA adjudication "
                        f"at workflow stage '{claim_stage}'."
                    ),
                },
            ],
            questions={
                "has_discharge_summary": {
                    "type": "noul",
                    "instructions": "Does the packet contain a hospital discharge summary (or pre-auth clinical summary)?",
                },
                "has_itemized_bill": {
                    "type": "noul",
                    "instructions": "Does the packet contain a line-by-line itemized hospital bill or detailed cost breakup?",
                },
                "has_diagnostic_proof": {
                    "type": "noul",
                    "instructions": "Does the packet include supporting laboratory or radiology diagnostic reports (e.g., CBC, USG, CT, Biometry) substantiating the primary diagnosis?",
                },
                "has_implant_invoice": {
                    "type": "noul",
                    "instructions": "Either no surgical implant/lens/clip is billed, OR a supporting implant MRP invoice/sticker is attached.",
                },
                "has_clinical_notes": {
                    "type": "noul",
                    "instructions": "Are doctor consultation notes, ER notes, or operative notes present in the packet?",
                },
                "ped_waiting_risk": {
                    "type": "score",
                    "instructions": "Rate the Pre-Existing Disease (PED) or Multi-Year Waiting Period risk shown in the clinical history.",
                    "criteria": [
                        "Acute onset illness or injury with no mention of chronic pre-existing history or multi-month symptoms.",
                        "Ambiguous symptom onset duration or borderline chronic comorbidities requiring policy tenure verification.",
                        "Explicit multi-month/multi-year symptom history (e.g., 18 months) or known chronic PED (k/c/o HTN/DM for years) or 2-year specific illness like Cataract/Hernia/Stones.",
                    ],
                },
                "route_to": {
                    "type": "choice",
                    "instructions": "Select the primary TPA adjudication workflow route for this packet.",
                    "criteria": {
                        "deep_clinical_audit": "Complete clinical & billing packet with room upgrade, PED/waiting-period nuances, or complex deductions requiring full audit.",
                        "fast_track_adjudication": "Clean, complete packet with diagnostic proof, clear acute onset, and standard billing.",
                        "query_missing_documents": "Missing mandatory diagnostic report (e.g., missing USG/Lab proof) or missing implant MRP invoice/sticker.",
                        "other": "Unreadable, unrelated, or corrupted document upload.",
                    },
                },
            },
        )
    )

    answers = decision.answers
    has_ds = _extract_binary(answers["has_discharge_summary"])
    has_bill = _extract_binary(answers["has_itemized_bill"])
    has_diag = _extract_binary(answers["has_diagnostic_proof"])
    has_imp = _extract_binary(answers["has_implant_invoice"])
    has_notes = _extract_binary(answers["has_clinical_notes"])

    ped_ans = answers["ped_waiting_risk"]
    ped_score = float(getattr(ped_ans, "score", 0.0))
    ped_conf = float(getattr(ped_ans, "confidence", 0.85))

    route_ans = answers["route_to"]
    route_choice = str(getattr(route_ans, "choice", "deep_clinical_audit"))
    route_conf = float(getattr(route_ans, "confidence", 0.85))
    if route_choice not in (
        "fast_track_adjudication",
        "deep_clinical_audit",
        "query_missing_documents",
        "other",
    ):
        route_choice = "deep_clinical_audit"

    escalate = bool(
        route_conf < 0.75
        or ped_score >= 0.80
        or has_diag.probability_yes < 0.50
        or route_choice in ("deep_clinical_audit", "query_missing_documents")
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return PacketTriageGate(
        has_discharge_summary=has_ds,
        has_itemized_bill=has_bill,
        has_diagnostic_proof=has_diag,
        has_implant_invoice=has_imp,
        has_clinical_notes=has_notes,
        ped_waiting_risk_score=round(ped_score, 3),
        ped_waiting_risk_confidence=round(ped_conf, 3),
        triage_route=route_choice,  # type: ignore[arg-type]
        triage_route_confidence=round(route_conf, 3),
        escalate_to_deep_audit=escalate,
        latency_ms=elapsed_ms,
    )

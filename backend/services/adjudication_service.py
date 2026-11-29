"""Stateless async adjudication orchestrator with progressive Server-Sent Events (SSE).

Runs blocking SDK calls inside `asyncio.to_thread` so FastAPI handles concurrent
claims and SSE streams without blocking the event loop.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.clinical_auditor import run_deep_clinical_audit
from backend.ai.extractor import extract_multimodal_claim_packet
from backend.ai.irdai_classifier import classify_line_items_batch
from backend.ai.triage_gate import run_multimodal_triage_gate
from backend.engine.calculator import (
    load_default_hospitals,
    load_default_policies,
    run_deterministic_waterfall,
)
from backend.repositories.repos import ClaimRepository, PolicyRepository
from backend.schemas import ClaimStage, OverrideState


def _sse_frame(event_name: str, payload: dict) -> str:
    return f"event: {event_name}\ndata: {json.dumps(payload)}\n\n"


async def stream_adjudication_pipeline(
    pdf_path: Path,
    pdf_filename: str,
    pdf_url: str,
    claim_stage: ClaimStage,
    policy_id: str,
    hospital_id: str,
    db_session: AsyncSession,
) -> AsyncGenerator[str, None]:
    policy_repo = PolicyRepository(db_session)
    claim_repo = ClaimRepository(db_session)

    policy_rules = await policy_repo.get_policy_rules(policy_id)
    if not policy_rules:
        policy_rules = load_default_policies().get(policy_id) or next(
            iter(load_default_policies().values())
        )

    hospital_rules = await policy_repo.get_hospital_rules(hospital_id)
    if not hospital_rules:
        hospital_rules = load_default_hospitals().get(hospital_id) or next(
            iter(load_default_hospitals().values())
        )

    try:
        # Stage 1: Gemini Decision 1 Multimodal Triage Gate (~200ms)
        triage = await asyncio.to_thread(
            run_multimodal_triage_gate, pdf_path, claim_stage.value
        )
        yield _sse_frame(
            "stage1_triage",
            {
                "triage_gate": triage.model_dump(mode="json"),
                "pdf_url": pdf_url,
                "pdf_filename": pdf_filename,
            },
        )

        # Stage 2: Gemini 4 Hydrogen Native Multimodal Extraction (No legacy OCR)
        extracted = await asyncio.to_thread(
            extract_multimodal_claim_packet,
            pdf_path,
            policy_rules["policy_id"],
            hospital_rules["hospital_id"],
        )
        yield _sse_frame(
            "stage2_extracted",
            {"extracted_packet": extracted.model_dump(mode="json")},
        )

        # Stage 3: Gemini Decision 1 Batch IRDAI & Billing-Head Classifier (~200ms)
        classified_items, classify_ms = await asyncio.to_thread(
            classify_line_items_batch, extracted.line_items
        )

        # Stage 4: Pure Deterministic 7-Step Financial Waterfall (< 5ms)
        waterfall = run_deterministic_waterfall(
            packet=extracted,
            classified_items=classified_items,
            policy=policy_rules,
            hospital=hospital_rules,
            claim_stage=claim_stage,
            overrides=OverrideState(),
        )
        yield _sse_frame(
            "stage3_4_waterfall",
            {
                "irdai_classification_ms": classify_ms,
                "classified_items": [c.model_dump(mode="json") for c in classified_items],
                "waterfall": waterfall.model_dump(mode="json"),
                "policy_rules": policy_rules,
                "hospital_rules": hospital_rules,
            },
        )

        # Stage 5: Gemini 4 Neon Deep Clinical-Financial Cross-Audit & Stateful Copilot
        clinical_audit = await asyncio.to_thread(
            run_deep_clinical_audit, triage, extracted, waterfall
        )

        claim_id = await claim_repo.create_full_claim_record(
            claim_stage=claim_stage.value,
            policy_id=policy_rules["policy_id"],
            hospital_id=hospital_rules["hospital_id"],
            pdf_filename=pdf_filename,
            pdf_path=str(pdf_path),
            triage=triage,
            extracted=extracted,
            classified_items=classified_items,
            waterfall=waterfall,
            clinical_audit=clinical_audit,
        )

        yield _sse_frame(
            "stage5_complete",
            {
                "claim_id": claim_id,
                "clinical_audit": clinical_audit.model_dump(mode="json"),
            },
        )
    except Exception as exc:
        yield _sse_frame("pipeline_error", {"detail": str(exc)})

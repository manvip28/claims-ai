"""TPA Adjudicator Desk API endpoints:
- Progressive SSE multi-model claim adjudication (`/adjudicate/stream`)
- Sample multi-document packet launcher (`/samples`)
- Instant human-in-the-loop override & sign-off persistence (`/{claim_id}/override`)
- Stateful Gemini 4 Neon Adjudicator Copilot (`/{claim_id}/copilot`)
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response, StreamingResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.clinical_auditor import ask_stateful_adjudicator_copilot
from backend.ai.tts_service import synthesize_patient_summary_audio
from backend.db.database import ROOT_DIR, get_db_session
from backend.engine.calculator import (
    load_default_hospitals,
    load_default_policies,
    run_deterministic_waterfall,
)
from backend.repositories.repos import ClaimRepository, PolicyRepository
from backend.schemas import (
    ClaimStage,
    ClassifiedLineItem,
    ExtractedClaimPacket,
    OverrideState,
)
from backend.services.adjudication_service import stream_adjudication_pipeline

router = APIRouter(prefix="/api/claims", tags=["TPA Adjudication"])

UPLOADS_DIR = ROOT_DIR / "uploads" / "claims"
SAMPLES_DIR = ROOT_DIR / "samples"
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)

SAMPLE_PACKETS = [
    {
        "sample_id": "packet1_appendectomy_final",
        "filename": "packet1_appendectomy_final.pdf",
        "title": "Case 1: Final Discharge — Room Upgrade + IRDAI Consumables + Tariff Leakage",
        "subtitle": "Rohan Mehta (38M) • Acute Appendicitis (K35.80) • Deluxe Room ₹10k vs ₹5k Cap • 6 Pages",
        "recommended_stage": "final_discharge",
        "policy_id": "POL_GOLD_5L",
        "hospital_id": "APOLLO_METRO_01",
    },
    {
        "sample_id": "packet2_cholecystitis_missing_usg",
        "filename": "packet2_cholecystitis_missing_usg.pdf",
        "title": "Case 2: Missing Diagnostic Proof & Implant Sticker → Hospital Query Loop",
        "subtitle": "Priya Nair (29F) • Acute Cholecystitis (K81.0) • Missing USG & Clip MRP Invoice • 4 Pages",
        "recommended_stage": "pre_auth",
        "policy_id": "POL_CARE_5L_FLEX",
        "hospital_id": "APOLLO_METRO_01",
    },
    {
        "sample_id": "packet3_cataract_ped_senior",
        "filename": "packet3_cataract_ped_senior.pdf",
        "title": "Case 3: Hidden PED / 2-Yr Waiting Period + ₹40k Cataract Sub-Limit + 20% Co-Pay",
        "subtitle": "Suresh Iyer (66M) • Right Eye Cataract (H25.9) • 14-Month Tenure • HTN x 5 yrs • 4 Pages",
        "recommended_stage": "final_discharge",
        "policy_id": "POL_SENIOR_5L",
        "hospital_id": "FORTIS_PPN_02",
    },
    {
        "sample_id": "packet4_dengue_icu_enhancement",
        "filename": "packet4_dengue_icu_enhancement.pdf",
        "title": "Case 4: Interim Enhancement — Dengue ICU Stay (Separate ICU Cap, 0% Ward Cut)",
        "subtitle": "Ananya Sharma (31F) • Severe Dengue (A97.1) • ICU ₹14k vs ₹10k Cap • Pre-Auth ₹45k → ₹1.20L",
        "recommended_stage": "enhancement",
        "policy_id": "POL_GOLD_5L",
        "hospital_id": "APOLLO_METRO_01",
    },
]


@router.get("/samples")
async def get_sample_packets() -> dict:
    enriched = []
    for s in SAMPLE_PACKETS:
        p = SAMPLES_DIR / s["filename"]
        enriched.append({**s, "exists": p.exists(), "pdf_url": f"/api/files/samples/{s['filename']}"})
    return {"samples": enriched}


@router.get("")
async def list_claims(session: AsyncSession = Depends(get_db_session)) -> dict:
    repo = ClaimRepository(session)
    return {"claims": await repo.list_recent_claims()}


@router.get("/{claim_id}")
async def get_claim_detail(
    claim_id: str, session: AsyncSession = Depends(get_db_session)
) -> dict:
    repo = ClaimRepository(session)
    policy_repo = PolicyRepository(session)
    claim = await repo.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    doc = await repo.get_latest_claim_document(claim_id)
    pdf_filename = doc.filename if doc else ""
    pdf_url = None
    if doc:
        p_str = doc.file_path.replace("\\", "/")
        bucket = "samples" if "/samples/" in p_str else "claims"
        pdf_url = f"/api/files/{bucket}/{Path(doc.filename).name}"

    policy_rules = await policy_repo.get_policy_rules(claim.policy_id) or load_default_policies().get(
        claim.policy_id
    )
    hospital_rules = (
        await policy_repo.get_hospital_rules(claim.hospital_id)
        or load_default_hospitals().get(claim.hospital_id)
    )

    return {
        "claim_id": claim.id,
        "patient_name": claim.patient_name,
        "policy_id": claim.policy_id,
        "hospital_id": claim.hospital_id,
        "current_stage": claim.current_stage,
        "status": claim.status,
        "sla_deadline_at": claim.sla_deadline_at.isoformat() if claim.sla_deadline_at else None,
        "pdf_url": pdf_url,
        "pdf_filename": pdf_filename,
        "policy_rules": policy_rules,
        "hospital_rules": hospital_rules,
        "triage_gate": claim.triage_gate_json,
        "extracted_packet": claim.extracted_packet_json,
        "classified_items": claim.classified_items_json,
        "waterfall": claim.waterfall_summary_json,
        "clinical_audit": claim.clinical_audit_json,
        "override_state": claim.override_state_json,
        "neon_interaction_id": claim.neon_interaction_id,
    }


@router.post("/adjudicate/stream")
async def adjudicate_claim_stream(
    claim_stage: ClaimStage = Form(default=ClaimStage.FINAL_DISCHARGE),
    policy_id: str = Form(default="POL_GOLD_5L"),
    hospital_id: str = Form(default="APOLLO_METRO_01"),
    sample_id: Optional[str] = Form(default=None),
    file: Optional[UploadFile] = File(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> StreamingResponse:
    if sample_id:
        match = next((s for s in SAMPLE_PACKETS if s["sample_id"] == sample_id), None)
        if not match:
            raise HTTPException(status_code=400, detail=f"Unknown sample_id '{sample_id}'")
        pdf_path = SAMPLES_DIR / match["filename"]
        if not pdf_path.exists():
            raise HTTPException(
                status_code=404,
                detail=f"Sample PDF {match['filename']} not generated yet. Run scripts/generate_samples.py.",
            )
        pdf_filename = match["filename"]
        pdf_url = f"/api/files/samples/{pdf_filename}"
    elif file is not None:
        safe_name = f"{uuid4().hex[:8]}_{Path(file.filename or 'claim.pdf').name}"
        pdf_path = UPLOADS_DIR / safe_name
        with pdf_path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        pdf_filename = safe_name
        pdf_url = f"/api/files/claims/{safe_name}"
    else:
        raise HTTPException(status_code=400, detail="Provide either a PDF file upload or sample_id.")

    generator = stream_adjudication_pipeline(
        pdf_path=pdf_path,
        pdf_filename=pdf_filename,
        pdf_url=pdf_url,
        claim_stage=claim_stage,
        policy_id=policy_id,
        hospital_id=hospital_id,
        db_session=session,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


class OverrideUpdatePayload(BaseModel):
    override_state: OverrideState
    sign_off_action: Optional[str] = None  # "approved" | "queried" | None


@router.post("/{claim_id}/override")
async def apply_human_override(
    claim_id: str,
    payload: OverrideUpdatePayload,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    claim_repo = ClaimRepository(session)
    policy_repo = PolicyRepository(session)
    claim = await claim_repo.get_claim(claim_id)
    if not claim or not claim.extracted_packet_json or not claim.classified_items_json:
        raise HTTPException(status_code=404, detail="Claim record incomplete or not found.")

    policy_rules = await policy_repo.get_policy_rules(claim.policy_id) or load_default_policies()[
        claim.policy_id
    ]
    hospital_rules = (
        await policy_repo.get_hospital_rules(claim.hospital_id)
        or load_default_hospitals()[claim.hospital_id]
    )

    packet = ExtractedClaimPacket.model_validate(claim.extracted_packet_json)
    classified = [ClassifiedLineItem.model_validate(c) for c in claim.classified_items_json]

    updated_wf = run_deterministic_waterfall(
        packet=packet,
        classified_items=classified,
        policy=policy_rules,
        hospital=hospital_rules,
        claim_stage=ClaimStage(claim.current_stage),
        overrides=payload.override_state,
    )

    action_name = f"sign_off_{payload.sign_off_action}" if payload.sign_off_action else "human_override"
    await claim_repo.record_human_override_or_signoff(
        claim_id=claim_id,
        action_type=action_name,
        override_state=payload.override_state,
        updated_waterfall=updated_wf,
        new_status=payload.sign_off_action,
    )

    return {
        "claim_id": claim_id,
        "status": payload.sign_off_action or claim.status,
        "waterfall": updated_wf.model_dump(mode="json"),
    }


class CopilotChatPayload(BaseModel):
    question: str
    previous_interaction_id: Optional[str] = None


@router.post("/{claim_id}/copilot")
async def chat_with_copilot(
    claim_id: str,
    payload: CopilotChatPayload,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    claim_repo = ClaimRepository(session)
    claim = await claim_repo.get_claim(claim_id)
    if not claim:
        raise HTTPException(status_code=404, detail="Claim not found")

    prev_id = payload.previous_interaction_id or claim.neon_interaction_id
    fallback_ctx = {
        "extracted_packet": claim.extracted_packet_json,
        "waterfall_summary": claim.waterfall_summary_json,
        "clinical_audit": claim.clinical_audit_json,
    }

    answer, new_interaction_id = await asyncio.to_thread(
        ask_stateful_adjudicator_copilot,
        payload.question,
        prev_id,
        fallback_ctx,
    )
    claim.neon_interaction_id = new_interaction_id
    await session.commit()

    return {
        "answer": answer,
        "interaction_id": new_interaction_id,
    }


class TtsRequestPayload(BaseModel):
    language: str = "en"  # "en" | "hi"


@router.post("/{claim_id}/tts")
async def generate_patient_audio_summary(
    claim_id: str,
    payload: TtsRequestPayload,
    session: AsyncSession = Depends(get_db_session),
) -> Response:
    claim_repo = ClaimRepository(session)
    claim = await claim_repo.get_claim(claim_id)
    if not claim or not claim.clinical_audit_json:
        raise HTTPException(status_code=404, detail="Claim clinical audit not found.")

    lang = "hi" if payload.language.lower().startswith("hi") else "en"
    summary_key = "patient_summary_hindi" if lang == "hi" else "patient_summary_english"
    summary_text = str(claim.clinical_audit_json.get(summary_key, "")).strip()
    if not summary_text:
        raise HTTPException(status_code=400, detail=f"No {lang} patient summary available.")

    try:
        audio_bytes, media_type = await asyncio.to_thread(
            synthesize_patient_summary_audio, summary_text, lang
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"TTS generation failed: {exc}") from exc

    return Response(content=audio_bytes, media_type=media_type)

"""Customer Policy Shield API endpoints:
- Catalog of policies & network hospitals (`/catalog`)
- Option 1: Upload Retail Policy PDF -> Fine-Print Red-Flag X-Ray + DB registration (`/policy-xray`)
- Option 2: Pre-Admission Room-Choice & Out-of-Pocket Simulator (`/simulate`)
"""

from __future__ import annotations

import asyncio
import shutil
from pathlib import Path
from typing import Optional
from uuid import uuid4

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ai.policy_xray import analyze_customer_policy_pdf
from backend.db.database import ROOT_DIR, get_db_session
from backend.engine.calculator import load_default_hospitals, load_default_policies
from backend.engine.simulator import run_customer_cost_simulator
from backend.repositories.repos import PolicyRepository
from backend.schemas import SimulatorRequest

router = APIRouter(prefix="/api/customer", tags=["Customer Policy Shield"])

POLICY_UPLOADS_DIR = ROOT_DIR / "uploads" / "policies"
SAMPLES_DIR = ROOT_DIR / "samples"
POLICY_UPLOADS_DIR.mkdir(parents=True, exist_ok=True)


@router.get("/catalog")
async def get_customer_catalog(session: AsyncSession = Depends(get_db_session)) -> dict:
    repo = PolicyRepository(session)
    policies = await repo.list_policies()
    hospitals = await repo.list_hospitals()
    sample_policy_pdf = SAMPLES_DIR / "sample_customer_policy_gold_5l.pdf"
    return {
        "policies": policies,
        "hospitals": hospitals,
        "sample_policy_doc": {
            "sample_id": "sample_customer_policy_gold_5l",
            "filename": "sample_customer_policy_gold_5l.pdf",
            "title": "Sample Retail Policy PDF — Suraksha Health Gold ₹5L (Fine-Print Edition)",
            "exists": sample_policy_pdf.exists(),
            "pdf_url": "/api/files/samples/sample_customer_policy_gold_5l.pdf",
        },
    }


@router.post("/policy-xray")
async def run_policy_xray_endpoint(
    use_sample: bool = Form(default=False),
    file: Optional[UploadFile] = File(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    if use_sample:
        pdf_path = SAMPLES_DIR / "sample_customer_policy_gold_5l.pdf"
        if not pdf_path.exists():
            raise HTTPException(
                status_code=404,
                detail="Sample policy PDF not generated yet. Run scripts/generate_samples.py.",
            )
        pdf_filename = pdf_path.name
        pdf_url = f"/api/files/samples/{pdf_filename}"
    elif file is not None:
        safe_name = f"{uuid4().hex[:8]}_{Path(file.filename or 'policy.pdf').name}"
        pdf_path = POLICY_UPLOADS_DIR / safe_name
        with pdf_path.open("wb") as out:
            shutil.copyfileobj(file.file, out)
        pdf_filename = safe_name
        pdf_url = f"/api/files/policies/{safe_name}"
    else:
        raise HTTPException(status_code=400, detail="Upload a policy PDF or set use_sample=true.")

    report = await asyncio.to_thread(analyze_customer_policy_pdf, pdf_path)
    repo = PolicyRepository(session)
    await repo.save_uploaded_policy_and_xray(
        report=report,
        pdf_filename=pdf_filename,
        pdf_path=str(pdf_path),
    )

    return {
        "pdf_url": pdf_url,
        "pdf_filename": pdf_filename,
        "report": report.model_dump(mode="json"),
    }


@router.post("/simulate")
async def simulate_hospitalization_cost(
    req: SimulatorRequest,
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    repo = PolicyRepository(session)
    policy = await repo.get_policy_rules(req.policy_id) or load_default_policies().get(req.policy_id)
    if not policy:
        raise HTTPException(status_code=404, detail=f"Policy '{req.policy_id}' not found.")

    hospital = await repo.get_hospital_rules(req.hospital_id) or load_default_hospitals().get(
        req.hospital_id
    )
    if not hospital:
        hospital = next(iter(load_default_hospitals().values()))

    result = run_customer_cost_simulator(req=req, policy=policy, hospital=hospital)
    return result.model_dump(mode="json")

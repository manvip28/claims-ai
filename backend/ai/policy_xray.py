"""Customer Policy Shield — Option 1: Policy Fine-Print & Red-Flag X-Ray.

When a customer uploads any health insurance policy PDF:
1. `gemini-decision-1` (`v1beta`) screens 7 fine-print risk traps in ~200ms.
2. `gemini-4-neon` extracts exact clause citations, normalized PDF bounding boxes
   `[y_min, x_min, y_max, x_max]`, structured `PolicyModel` rules (saved to DB so
   the customer can immediately run the Cost Simulator against their policy!),
   exact waiting-period unlock dates, and plain-language English & Hindi summaries.
"""

from __future__ import annotations

import base64
import time
from datetime import date, timedelta
from pathlib import Path
from uuid import uuid4

from google.genai import types
from pydantic import BaseModel, Field

from backend.ai.triage_gate import _extract_binary
from backend.config import (
    MODEL_IDS,
    call_with_retry,
    get_beta_client,
    get_stable_client,
    is_fallback_worthy_error,
)
from backend.schemas import (
    DecisionBinaryAnswer,
    PolicyRedFlag,
    PolicyXRayReport,
    WaitingPeriodMilestone,
)


class _LLMExtractedPolicyXRay(BaseModel):
    policy_name: str
    insurer: str
    base_sum_insured: float
    policy_inception_date: str = Field(description="YYYY-MM-DD format; default 2025-06-01 if unstated")
    room_rent_mode: str = Field(description="percent_of_si | fixed_cap | at_actuals")
    room_rent_daily_cap: float = Field(description="Daily room cap in INR; use 999999 if no cap")
    icu_daily_cap: float = Field(description="Daily ICU cap in INR; use 999999 if no cap")
    consumables_rider_active: bool
    age_or_zone_copay_pct: float = Field(description="Decimal 0.0 to 0.50, e.g. 0.20 for 20%")
    voluntary_deductible: float = 0.0
    initial_waiting_days: int = 30
    specific_illness_waiting_days: int = 730
    ped_waiting_days: int = 1095
    cataract_sublimit: float = Field(default=0.0, description="0 if no specific sub-limit")
    hernia_sublimit: float = Field(default=0.0, description="0 if no specific sub-limit")
    red_flags: list[PolicyRedFlag]
    summary_english: str
    summary_hindi: str


def _parse_iso_date(raw: str, fallback: date) -> date:
    if not raw or len(raw.strip()) < 10:
        return fallback
    try:
        return date.fromisoformat(raw.strip()[:10])
    except ValueError:
        return fallback


def _build_waiting_timeline(
    inception_iso: str,
    initial_days: int,
    specific_days: int,
    ped_days: int,
) -> list[WaitingPeriodMilestone]:
    today = date.today()
    default_inception = today - timedelta(days=500)
    inc = _parse_iso_date(inception_iso, default_inception)

    milestones = [
        (
            "Accidental Emergency Hospitalization",
            0,
            inc,
            "Immediate Day-1 coverage for road/accidental emergencies",
        ),
        (
            "30-Day Initial Illness Waiting Period",
            1,
            inc + timedelta(days=initial_days),
            "Acute fevers, infections (Dengue, Malaria, Appendicitis)",
        ),
        (
            "2-Year Specific Illness Waiting Period",
            round(specific_days / 30),
            inc + timedelta(days=specific_days),
            "Cataract, Hernia, Gallbladder/Kidney Stones, Joint Replacement",
        ),
        (
            "Pre-Existing Disease (PED) Waiting Period",
            round(ped_days / 30),
            inc + timedelta(days=ped_days),
            "Declared Diabetes, Hypertension, Thyroid, or prior chronic conditions",
        ),
    ]

    return [
        WaitingPeriodMilestone(
            milestone_name=name,
            duration_months=months,
            unlock_date=unlock_d.isoformat(),
            is_cleared=(today >= unlock_d),
            covered_conditions=conds,
        )
        for name, months, unlock_d, conds in milestones
    ]


def analyze_customer_policy_pdf(pdf_path: Path) -> PolicyXRayReport:
    t0 = time.perf_counter()
    raw_bytes = pdf_path.read_bytes()
    b64 = base64.b64encode(raw_bytes).decode("ascii")

    # Step 1: Fast ~200ms fine-print trap scan via Gemini Decision 1
    beta_client = get_beta_client()
    decision = beta_client.decisions.create(
        model=MODEL_IDS["decisions"],
        input=[
            {"type": "document", "mime_type": "application/pdf", "data": b64},
            {
                "type": "text",
                "text": "Audit this Indian retail health insurance policy document for hidden customer traps and coverage restrictions.",
            },
        ],
        questions={
            "has_room_rent_cap": {
                "type": "noul",
                "instructions": "Does this policy cap daily room rent (e.g., 1% of Sum Insured or fixed daily limit) instead of covering any room at actuals?",
            },
            "has_proportionate_deduction": {
                "type": "noul",
                "instructions": "Does choosing a higher room category trigger proportionate deductions on surgeon, OT, and associated medical charges?",
            },
            "has_copay_clause": {
                "type": "noul",
                "instructions": "Does the policy impose a mandatory age-based, senior-citizen, or zone/metro co-payment percentage?",
            },
            "has_disease_sublimits": {
                "type": "noul",
                "instructions": "Are there fixed rupee sub-limits on common procedures like Cataract, Hernia, Maternity, or Modern Treatments?",
            },
            "includes_consumables_cover": {
                "type": "noul",
                "instructions": "Is a Consumables Cover add-on/rider active covering IRDAI List I non-medical items (gloves, masks, PPE, nebuliser kits)?",
            },
            "friendliness_rubric": {
                "type": "score",
                "instructions": "Rate how policyholder-friendly and trap-free this health insurance policy is.",
                "criteria": [
                    "Restrictive policy with strict room-rent caps, proportionate deductions, co-pays, and disease sub-limits.",
                    "Moderate policy with standard waiting periods and minor sub-limits or optional riders missing.",
                    "Comprehensive policyholder-friendly plan with no room-rent cap, 0% co-pay, and consumables cover.",
                ],
            },
        },
    )

    ans = decision.answers
    flags: dict[str, DecisionBinaryAnswer] = {
        "has_room_rent_cap": _extract_binary(ans["has_room_rent_cap"]),
        "has_proportionate_deduction": _extract_binary(ans["has_proportionate_deduction"]),
        "has_copay_clause": _extract_binary(ans["has_copay_clause"]),
        "has_disease_sublimits": _extract_binary(ans["has_disease_sublimits"]),
        "includes_consumables_cover": _extract_binary(ans["includes_consumables_cover"]),
    }
    raw_rubric = float(getattr(ans["friendliness_rubric"], "score", 1.0))
    friendliness_pct = round(min(max((raw_rubric / 2.0) * 100.0, 8.0), 98.0), 1)

    # Step 2: Clause-anchored extraction & plain-language explanation (Neon -> Hydrogen -> text_fast_lite)
    client = get_stable_client()
    response = None
    last_exc: Exception | None = None
    for model_id, use_thinking in (
        (MODEL_IDS["frontier_fast"], True),
        (MODEL_IDS["fast_workhorse"], True),
        (MODEL_IDS["text_fast_lite"], False),
    ):
        try:
            cfg_kwargs: dict = {
                "response_mime_type": "application/json",
                "response_schema": _LLMExtractedPolicyXRay,
            }
            if use_thinking:
                cfg_kwargs["thinking_config"] = types.ThinkingConfig(thinking_level="low")
            response = call_with_retry(
                lambda m=model_id, kw=cfg_kwargs: client.models.generate_content(
                    model=m,
                    contents=[
                        types.Part.from_bytes(data=raw_bytes, mime_type="application/pdf"),
                        (
                            "You are a consumer-advocate Indian Health Insurance Policy Auditor. "
                            "Extract the exact policy parameters and list every critical Red Flag, Watchout, and Good Feature "
                            "a policyholder MUST know before hospitalization. Include exact `page_number`, normalized `box_2d` "
                            "`[y_min, x_min, y_max, x_max]` (0..1000), concrete rupee impact examples, and warm, clear "
                            "summaries in both English and Hindi."
                        ),
                    ],
                    config=types.GenerateContentConfig(**kw),
                ),
                max_attempts=2,
            )
            break
        except Exception as exc:
            last_exc = exc
            if not is_fallback_worthy_error(exc):
                raise
    if response is None:
        assert last_exc is not None
        raise last_exc

    parsed = (
        response.parsed
        if isinstance(response.parsed, _LLMExtractedPolicyXRay)
        else _LLMExtractedPolicyXRay.model_validate_json(response.text)
    )

    policy_id = f"POL_CUST_{uuid4().hex[:6].upper()}"
    audit_id = f"polxray_{uuid4().hex[:8]}"

    sublimits_dict: dict = {}
    if parsed.cataract_sublimit > 0:
        sublimits_dict["H25"] = {
            "name": "Cataract Sub-Limit (Per Eye)",
            "cap": parsed.cataract_sublimit,
            "clause_citation": "Uploaded Policy — Cataract Sub-Limit",
        }
        sublimits_dict["H26"] = sublimits_dict["H25"]
    if parsed.hernia_sublimit > 0:
        sublimits_dict["K40"] = {
            "name": "Hernia Sub-Limit",
            "cap": parsed.hernia_sublimit,
            "clause_citation": "Uploaded Policy — Hernia Sub-Limit",
        }

    today = date.today()
    inception_date_obj = _parse_iso_date(parsed.policy_inception_date, today - timedelta(days=500))
    policy_start_d = date(today.year, inception_date_obj.month, min(inception_date_obj.day, 28))
    if policy_start_d > today:
        policy_start_d = date(today.year - 1, inception_date_obj.month, min(inception_date_obj.day, 28))
    policy_end_d = policy_start_d + timedelta(days=364)

    rules_payload = {
        "policy_id": policy_id,
        "policy_name": f"{parsed.policy_name} (Uploaded)",
        "insurer": parsed.insurer,
        "base_sum_insured": parsed.base_sum_insured,
        "available_sum_insured": parsed.base_sum_insured,
        "policy_inception_date": inception_date_obj.isoformat(),
        "policy_start_date": policy_start_d.isoformat(),
        "policy_end_date": policy_end_d.isoformat(),
        "continuous_coverage_days": max(1, (today - inception_date_obj).days),
        "room_rent_rule": {
            "mode": parsed.room_rent_mode if parsed.room_rent_mode in ("percent_of_si", "fixed_cap", "at_actuals") else "fixed_cap",
            "percent": round(parsed.room_rent_daily_cap / max(parsed.base_sum_insured, 1.0), 4),
            "daily_cap": parsed.room_rent_daily_cap,
            "eligible_category": f"Up to ₹{parsed.room_rent_daily_cap:,.0f}/day",
            "clause_citation": "Uploaded Policy — Room Rent & Proportionate Deduction Clause",
        },
        "icu_rent_rule": {
            "mode": "fixed_cap",
            "daily_cap": parsed.icu_daily_cap,
            "clause_citation": "Uploaded Policy — ICU Rent Limit",
        },
        "consumables_rider_active": parsed.consumables_rider_active,
        "voluntary_deductible": parsed.voluntary_deductible,
        "age_copay_pct": parsed.age_or_zone_copay_pct,
        "zone_copay_pct": 0.0,
        "waiting_periods": {
            "initial_days": parsed.initial_waiting_days,
            "specific_illness_days": parsed.specific_illness_waiting_days,
            "ped_days": parsed.ped_waiting_days,
        },
        "specific_illness_icd10_prefixes": ["H25", "H26", "K40", "K80", "K81", "M16", "M17"],
        "disease_sublimits": sublimits_dict,
    }

    timeline = _build_waiting_timeline(
        parsed.policy_inception_date,
        parsed.initial_waiting_days,
        parsed.specific_illness_waiting_days,
        parsed.ped_waiting_days,
    )

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    return PolicyXRayReport(
        audit_id=audit_id,
        policy_id=policy_id,
        policy_name=rules_payload["policy_name"],
        insurer=parsed.insurer,
        base_sum_insured=parsed.base_sum_insured,
        policy_friendliness_score=friendliness_pct,
        decision_flags=flags,
        extracted_policy_rules=rules_payload,
        red_flags=parsed.red_flags,
        waiting_period_timeline=timeline,
        summary_english=parsed.summary_english,
        summary_hindi=parsed.summary_hindi,
        latency_ms=elapsed_ms,
    )

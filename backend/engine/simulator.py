"""Customer Policy Shield — Option 2: Pre-Admission Out-of-Pocket & Room-Choice Simulator.

Uses the exact same 7-step deterministic waterfall engine to show a customer how much
picking an upgraded hospital room actually costs once cascading proportionate deductions
hit Surgeon, OT, Anesthetist, and Diagnostic fees.
"""

from __future__ import annotations

from datetime import date, timedelta

from backend.engine.calculator import _compute_daily_cap, run_deterministic_waterfall
from backend.schemas import (
    ClaimStage,
    ClassifiedLineItem,
    DiagnosisEntry,
    ExtractedClaimPacket,
    LineItemBucket,
    SimulatedScenarioOutcome,
    SimulatorRequest,
    SimulatorResponse,
)

PROCEDURE_DOC_CHECKLISTS: dict[str, list[str]] = {
    "K35": [
        "Signed Ultrasound (USG) Abdomen / CT Abdomen report confirming acute appendicitis",
        "Complete Blood Count (CBC) report showing WBC / inflammatory markers",
        "Operative (OT) notes + Histopathology acknowledgement slip at discharge",
        "Itemized final hospital & pharmacy breakup bill (not just package summary)",
    ],
    "K80": [
        "Signed USG Whole Abdomen report confirming cholelithiasis / gallbladder calculi",
        "Liver Function Test (LFT) report",
        "Laparoscopic port / clip applier MRP invoice & sticker (if billed separately)",
        "Doctor consultation paper recording exact duration of symptoms",
    ],
    "K81": [
        "Signed USG Whole Abdomen report confirming acute cholecystitis",
        "CBC + Liver Function Test (LFT) reports",
        "Implant / Titanium clip MRP invoice & pouch sticker (if billed)",
        "Detailed itemized hospital & pharmacy breakup",
    ],
    "H25": [
        "A-Scan Biometry & Keratometry diagnostic report for the operated eye",
        "Original Intraocular Lens (IOL) box barcode / MRP sticker pasted on invoice",
        "Ophthalmologist note stating duration of vision diminution",
        "Pre-auth approval copy + Daycare discharge summary",
    ],
}


def _simulate_single_room_choice(
    label: str,
    daily_room_rent: float,
    req: SimulatorRequest,
    policy: dict,
    hospital: dict,
) -> SimulatedScenarioOutcome:
    room_total = round(daily_room_rent * req.stay_days, 2)
    consumables_total = round(req.estimated_total_bill * req.consumables_estimate_pct, 2)
    pharmacy_total = round(req.estimated_total_bill * req.pharmacy_implant_pct, 2)
    # Associated medical (surgeon + anesthetist + OT + diagnostics) is fixed hospital clinical estimate
    base_cap = _compute_daily_cap(policy.get("room_rent_rule", {}), float(policy["base_sum_insured"]))
    baseline_room_total = round(min(daily_room_rent, base_cap) * req.stay_days, 2)
    associated_medical = max(
        0.0,
        round(req.estimated_total_bill - baseline_room_total - consumables_total - pharmacy_total, 2),
    )
    gross_scenario = round(room_total + associated_medical + pharmacy_total + consumables_total, 2)

    adm_date = date.today()
    try:
        p_start = date.fromisoformat(str(policy.get("policy_start_date", ""))[:10])
        p_end = date.fromisoformat(str(policy.get("policy_end_date", ""))[:10])
        if adm_date < p_start:
            adm_date = p_start
        elif adm_date > p_end:
            adm_date = p_end
    except ValueError:
        pass
    packet = ExtractedClaimPacket(
        patient_name="Policyholder Simulation",
        patient_age=40,
        patient_gender="M",
        hospital_name=hospital["hospital_name"],
        hospital_id=hospital["hospital_id"],
        policy_id=policy["policy_id"],
        admission_date=adm_date,
        discharge_date=adm_date + timedelta(days=req.stay_days),
        length_of_stay_days=req.stay_days,
        ward_days=req.stay_days,
        room_category_occupied=label,
        actual_daily_room_rent=daily_room_rent,
        diagnoses=[DiagnosisEntry(description=req.planned_procedure_name, icd10_code=req.icd10_code)],
        procedures_performed=[req.planned_procedure_name],
    )

    items = [
        ClassifiedLineItem(
            line_id="SIM_ROOM",
            raw_description=f"Room Rent ({label})",
            quantity=float(req.stay_days),
            unit_rate=daily_room_rent,
            total_amount=room_total,
            bucket=LineItemBucket.PAYABLE_ROOM_RENT,
        ),
        ClassifiedLineItem(
            line_id="SIM_ASSOC",
            raw_description="Surgeon, Anesthetist, OT & Diagnostic Charges",
            quantity=1.0,
            unit_rate=associated_medical,
            total_amount=associated_medical,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="SIM_PHARM",
            raw_description="Medicines, IV Fluids & Implants (at MRP — Exempt)",
            quantity=1.0,
            unit_rate=pharmacy_total,
            total_amount=pharmacy_total,
            bucket=LineItemBucket.PAYABLE_PHARMACY_IMPLANT,
        ),
        ClassifiedLineItem(
            line_id="SIM_CONS",
            raw_description="Gloves, Masks, Nebuliser & Consumables (IRDAI List I-IV)",
            quantity=1.0,
            unit_rate=consumables_total,
            total_amount=consumables_total,
            bucket=LineItemBucket.IRDAI_LIST_1_OPTIONAL,
        ),
    ]

    wf = run_deterministic_waterfall(
        packet=packet,
        classified_items=items,
        policy=policy,
        hospital=hospital,
        claim_stage=ClaimStage.PRE_AUTH,
    )

    return SimulatedScenarioOutcome(
        scenario_label=label,
        daily_room_rent=daily_room_rent,
        gross_estimate=wf.gross_billed_amount,
        insurer_payable=wf.net_admissible_payable,
        customer_out_of_pocket=wf.patient_out_of_pocket,
        room_and_proportionate_loss=wf.step3_room_and_proportionate_deduction,
        consumables_loss=wf.step1_irdai_non_payable_deduction,
        sublimit_or_copay_loss=round(
            wf.step4_disease_sublimit_deduction + wf.step5_copay_deduction, 2
        ),
    )


def run_customer_cost_simulator(
    req: SimulatorRequest,
    policy: dict,
    hospital: dict,
) -> SimulatorResponse:
    eligible_cap = _compute_daily_cap(
        policy.get("room_rent_rule", {}), float(policy["base_sum_insured"])
    )
    safe_room_rate = min(req.chosen_daily_room_rent, eligible_cap)

    safe_outcome = _simulate_single_room_choice(
        label=f"Within Policy Cap (₹{safe_room_rate:,.0f}/day)",
        daily_room_rent=safe_room_rate,
        req=req,
        policy=policy,
        hospital=hospital,
    )
    chosen_outcome = _simulate_single_room_choice(
        label=f"Selected Room (₹{req.chosen_daily_room_rent:,.0f}/day)",
        daily_room_rent=req.chosen_daily_room_rent,
        req=req,
        policy=policy,
        hospital=hospital,
    )

    extra_penalty = max(
        0.0,
        round(chosen_outcome.customer_out_of_pocket - safe_outcome.customer_out_of_pocket, 2),
    )

    if extra_penalty > 0:
        room_diff_only = max(0.0, (req.chosen_daily_room_rent - safe_room_rate) * req.stay_days)
        headline = (
            f"Room Trap Alert: Upgrading room rent by ₹{room_diff_only:,.0f} across {req.stay_days} day(s) "
            f"triggers ₹{extra_penalty:,.0f} in extra out-of-pocket deductions due to cascading proportionate cuts on surgeon & OT fees!"
        )
    else:
        headline = (
            f"Safe Choice: ₹{req.chosen_daily_room_rent:,.0f}/day stays within your ₹{eligible_cap:,.0f}/day cap — "
            "0% proportionate deduction will apply."
        )

    prefix3 = req.icd10_code.upper().strip()[:3]
    checklist = PROCEDURE_DOC_CHECKLISTS.get(
        prefix3,
        [
            "Signed diagnostic lab / imaging report confirming the primary diagnosis",
            "First consultation paper clearly stating exact duration of presenting symptoms",
            "Original MRP invoice + barcode sticker for any stent, mesh, or implant used",
            "Detailed line-by-line itemized hospital & pharmacy breakup bill",
        ],
    )

    return SimulatorResponse(
        policy_name=policy["policy_name"],
        eligible_daily_room_limit=eligible_cap,
        stay_within_cap=safe_outcome,
        chosen_room_scenario=chosen_outcome,
        extra_penalty_from_room_upgrade=extra_penalty,
        recommendation_headline=headline,
        anti_query_document_checklist=checklist,
        preauth_timing_guidance=(
            "Planned Admission: Submit Cashless Pre-Auth form + diagnostic reports at least 48 hours prior. "
            "Emergency Admission: Intimate TPA within 24 hours; TPA must decide Pre-Auth within 60 minutes per IRDAI 2024 norms."
        ),
    )

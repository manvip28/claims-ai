"""Comprehensive unit tests for the 7-step Deterministic Adjudication Engine & Customer Simulator."""

from __future__ import annotations

from datetime import date

from backend.engine.calculator import (
    load_default_hospitals,
    load_default_policies,
    run_deterministic_waterfall,
)
from backend.engine.simulator import run_customer_cost_simulator
from backend.schemas import (
    ClaimStage,
    ClassifiedLineItem,
    DiagnosisEntry,
    ExtractedClaimPacket,
    LineItemBucket,
    OverrideAction,
    OverrideState,
    SimulatorRequest,
)


def _sample_appendectomy_packet_and_items() -> tuple[ExtractedClaimPacket, list[ClassifiedLineItem]]:
    packet = ExtractedClaimPacket(
        patient_name="Rohan Mehta",
        patient_age=38,
        patient_gender="Male",
        hospital_name="Lifeline Metro Multispeciality Hospital, Mumbai",
        hospital_id="APOLLO_METRO_01",
        policy_id="POL_GOLD_5L",
        admission_date=date(2026, 11, 24),
        discharge_date=date(2026, 11, 27),
        length_of_stay_days=3,
        ward_days=3,
        room_category_occupied="Deluxe Room",
        actual_daily_room_rent=10000.0,
        preauth_approved_reserve=65000.0,
        diagnoses=[DiagnosisEntry(description="Acute Appendicitis", icd10_code="K35.80")],
        procedures_performed=["Laparoscopic Appendectomy"],
    )

    items = [
        ClassifiedLineItem(
            line_id="L01",
            raw_description="DELUXE ROOM RENT",
            quantity=3,
            unit_rate=10000,
            total_amount=30000,
            bucket=LineItemBucket.PAYABLE_ROOM_RENT,
        ),
        ClassifiedLineItem(
            line_id="L02",
            raw_description="SURGEON FEE LAP APPENDECTOMY",
            standardized_key="SURGEON_LAP_APPENDECTOMY",
            quantity=1,
            unit_rate=45000,
            total_amount=45000,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="L06",
            raw_description="USG WHOLE ABDOMEN",
            standardized_key="USG_ABDOMEN",
            billing_date="2026-11-24",
            quantity=1,
            unit_rate=4500,
            total_amount=4500,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="L07",
            raw_description="CBC STAT",
            standardized_key="CBC",
            billing_date="2026-11-24",
            quantity=1,
            unit_rate=800,
            total_amount=800,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="L08",
            raw_description="CBC STAT DUPLICATE",
            standardized_key="CBC",
            billing_date="2026-11-24",
            quantity=1,
            unit_rate=800,
            total_amount=800,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="L09",
            raw_description="PULSE OXIMETER CHRG",
            standardized_key="PULSE_OXIMETER",
            quantity=3,
            unit_rate=1000,
            total_amount=3000,
            bucket=LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL,
        ),
        ClassifiedLineItem(
            line_id="L10",
            raw_description="IV PHARMACY AT MRP",
            quantity=1,
            unit_rate=24000,
            total_amount=24000,
            bucket=LineItemBucket.PAYABLE_PHARMACY_IMPLANT,
        ),
        ClassifiedLineItem(
            line_id="L11",
            raw_description="GLV STER 7.5 + PPE KIT",
            quantity=1,
            unit_rate=6200,
            total_amount=6200,
            bucket=LineItemBucket.IRDAI_LIST_1_OPTIONAL,
        ),
        ClassifiedLineItem(
            line_id="L13",
            raw_description="ADMN KIT",
            quantity=1,
            unit_rate=2200,
            total_amount=2200,
            bucket=LineItemBucket.IRDAI_LIST_2_ROOM_SUBSUMED,
        ),
    ]
    return packet, items


def test_proportionate_deduction_tariff_leakage_and_rider_toggle():
    policies = load_default_policies()
    hospitals = load_default_hospitals()
    packet, items = _sample_appendectomy_packet_and_items()

    wf_off = run_deterministic_waterfall(
        packet=packet,
        classified_items=items,
        policy=policies["POL_GOLD_5L"],
        hospital=hospitals["APOLLO_METRO_01"],
        claim_stage=ClaimStage.FINAL_DISCHARGE,
    )

    # Room ratio = 5000 / 10000 = 0.50 (50% proportionate cut on associated medical ONLY)
    assert wf_off.room_proportionate_ratio == 0.5
    # IRDAI Step 1: List I (6200) + List II (2200) = 8400 when Consumables Rider is OFF
    assert wf_off.step1_irdai_non_payable_deduction == 8400.0
    # Step 2: Surgeon excess (5000) + USG excess (2300) + CBC1 excess (200) + CBC2 duplicate (800) + PulseOx unbundled (3000) = 11300
    assert wf_off.step2_duplicate_unbundling_tariff_deduction == 11300.0
    # Pharmacy (24000) must have ZERO proportionate deduction!
    pharm_row = next(r for r in wf_off.adjudicated_items if r.line_id == "L10")
    assert pharm_row.room_or_proportionate_deduction == 0.0
    assert pharm_row.admissible_before_caps == 24000.0

    # Flipping Consumables Rider ON restores exactly ₹6,200 of IRDAI List I without touching List II!
    wf_rider_on = run_deterministic_waterfall(
        packet=packet,
        classified_items=items,
        policy=policies["POL_GOLD_5L"],
        hospital=hospitals["APOLLO_METRO_01"],
        overrides=OverrideState(consumables_rider_override=True),
    )
    assert wf_rider_on.step1_irdai_non_payable_deduction == 2200.0
    assert wf_rider_on.net_admissible_payable == wf_off.net_admissible_payable + 6200.0


def test_waiting_period_sublimit_and_senior_copay():
    policies = load_default_policies()
    hospitals = load_default_hospitals()

    cataract_packet = ExtractedClaimPacket(
        patient_name="Suresh Iyer",
        patient_age=66,
        patient_gender="Male",
        hospital_name="Sunrise Care Super Speciality Hospital",
        hospital_id="FORTIS_PPN_02",
        policy_id="POL_SENIOR_5L",
        admission_date=date(2026, 11, 27),
        discharge_date=date(2026, 11, 27),
        length_of_stay_days=1,
        ward_days=1,
        room_category_occupied="Daycare Single",
        actual_daily_room_rent=4500.0,
        past_medical_history_notes="k/c/o HTN x 5 yrs",
        symptom_onset_notes="blurring of vision since 18 months",
        diagnoses=[DiagnosisEntry(description="Senile Cataract", icd10_code="H25.9")],
    )
    items = [
        ClassifiedLineItem(
            line_id="C01",
            raw_description="PHACO PACKAGE + IOL",
            quantity=1,
            unit_rate=60000,
            total_amount=60000,
            bucket=LineItemBucket.PAYABLE_PHARMACY_IMPLANT,
        )
    ]

    # Blocked by 2-year Cataract waiting period (tenure 430 days < 730 days)
    wf_blocked = run_deterministic_waterfall(
        packet=cataract_packet,
        classified_items=items,
        policy=policies["POL_SENIOR_5L"],
        hospital=hospitals["FORTIS_PPN_02"],
    )
    assert wf_blocked.eligibility_blocked is True
    assert wf_blocked.net_admissible_payable == 0.0

    # When adjudicator waives waiting period -> ₹40,000 Cataract sub-limit + 20% Senior Co-Pay = ₹32,000!
    wf_waived = run_deterministic_waterfall(
        packet=cataract_packet,
        classified_items=items,
        policy=policies["POL_SENIOR_5L"],
        hospital=hospitals["FORTIS_PPN_02"],
        overrides=OverrideState(
            waive_waiting_period=True,
            line_overrides={"C01": OverrideAction.FORCE_PAYABLE},
        ),
    )
    assert wf_waived.eligibility_blocked is False
    assert wf_waived.step4_disease_sublimit_deduction == 20000.0
    assert wf_waived.step5_copay_deduction == 8000.0
    assert wf_waived.net_admissible_payable == 32000.0


def test_customer_room_upgrade_simulator():
    policies = load_default_policies()
    hospitals = load_default_hospitals()
    sim = run_customer_cost_simulator(
        req=SimulatorRequest(
            policy_id="POL_GOLD_5L",
            hospital_id="APOLLO_METRO_01",
            planned_procedure_name="Laparoscopic Appendectomy",
            icd10_code="K35.80",
            stay_days=3,
            estimated_total_bill=150000.0,
            chosen_daily_room_rent=10000.0,
        ),
        policy=policies["POL_GOLD_5L"],
        hospital=hospitals["APOLLO_METRO_01"],
    )
    # Upgrading from ₹5k/day to ₹10k/day (only ₹15k room rent difference) must cost > ₹40k due to 50% cascading cut!
    assert sim.extra_penalty_from_room_upgrade > 40000.0
    assert len(sim.anti_query_document_checklist) >= 3

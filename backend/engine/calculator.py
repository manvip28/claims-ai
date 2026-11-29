"""Stage 4: Pure, Side-Effect-Free 7-Step Deterministic Financial Waterfall Engine.

Zero LLM arithmetic. Evaluates:
  Pre-Check: Active window, 30-day initial wait, 2-year specific-illness ICD-10 wait, PED wait
  Step 1: IRDAI Non-Payables (Lists I-IV, with Consumables Rider override on List I)
  Step 2: Same-day Duplicate Charge, PPN Package Unbundling & Hospital SOC Rate Variance
  Step 3: Room-Rent & ICU Limits + Proportionate Deduction (ONLY on Associated Medical;
          Pharmacy/Medicines & MRP Implants are 100% EXEMPT per IRDAI guidelines)
  Step 4: Disease / Procedure Sub-Limits (ICD-10 prefix match)
  Step 5: Voluntary Deductible & Age/Zone Co-Payment %
  Step 6: Available Sum Insured Cap
  Step 7: Final Net Admissible Payable vs. Patient Out-of-Pocket + Clause-Cited Audit Trail
"""

from __future__ import annotations

import json
import time
from datetime import date
from pathlib import Path
from typing import Optional

from backend.config import IRDAI_SLA_MINUTES
from backend.schemas import (
    AdjudicatedLineItem,
    ClaimStage,
    ClassifiedLineItem,
    EligibilityFinding,
    ExtractedClaimPacket,
    LineDeductionBreakdown,
    LineItemBucket,
    OverrideAction,
    OverrideState,
    WaterfallSummary,
)

DATA_DIR = Path(__file__).resolve().parent / "data"


def load_irdai_master() -> dict:
    return json.loads((DATA_DIR / "irdai_master.json").read_text(encoding="utf-8"))


def load_default_policies() -> dict:
    return json.loads((DATA_DIR / "policies.json").read_text(encoding="utf-8"))["policies"]


def load_default_hospitals() -> dict:
    return json.loads((DATA_DIR / "hospital_tariffs.json").read_text(encoding="utf-8"))["hospitals"]


def match_irdai_alias(raw_description: str, irdai_master: Optional[dict] = None) -> tuple[Optional[LineItemBucket], Optional[str]]:
    """Deterministic fast lexical fallback/verification against IRDAI Lists I-IV aliases."""
    master = irdai_master or load_irdai_master()
    text = raw_description.lower().strip()
    for list_key, list_obj in master.get("lists", {}).items():
        for item in list_obj.get("items", []):
            for alias in item.get("aliases", []):
                if alias in text:
                    return LineItemBucket(list_key), f"{item['code']}: {item['canonical_name']}"
    return None, None


def _compute_daily_cap(rule: dict, base_sum_insured: float) -> float:
    mode = rule.get("mode", "fixed_cap")
    if mode == "at_actuals":
        return 1e9
    if mode == "percent_of_si":
        pct_val = round(base_sum_insured * float(rule.get("percent", 0.01)), 2)
        explicit = rule.get("daily_cap")
        return float(min(pct_val, explicit)) if explicit else pct_val
    return float(rule.get("daily_cap", 5000.0))


def evaluate_policy_eligibility(
    packet: ExtractedClaimPacket,
    policy: dict,
    waive_waiting: bool = False,
) -> tuple[bool, list[EligibilityFinding]]:
    findings: list[EligibilityFinding] = []
    blocked = False

    start_d = date.fromisoformat(policy["policy_start_date"])
    end_d = date.fromisoformat(policy["policy_end_date"])
    inception_d = date.fromisoformat(policy["policy_inception_date"])
    coverage_days = int(
        policy.get("continuous_coverage_days", (packet.admission_date - inception_d).days)
    )

    if not (start_d <= packet.admission_date <= end_d):
        blocked = True
        findings.append(
            EligibilityFinding(
                code="POLICY_INACTIVE",
                severity="blocker",
                clause_citation="Policy Schedule — Coverage Period",
                message=f"Admission date {packet.admission_date} falls outside active policy period ({start_d} to {end_d}).",
            )
        )
    else:
        findings.append(
            EligibilityFinding(
                code="POLICY_ACTIVE",
                severity="pass",
                clause_citation="Policy Schedule — Coverage Period",
                message=f"Policy active on admission ({packet.admission_date}); continuous tenure: {coverage_days} days.",
            )
        )

    waits = policy.get("waiting_periods", {})
    initial_wait = int(waits.get("initial_days", 30))
    specific_wait = int(waits.get("specific_illness_days", 730))
    ped_wait = int(waits.get("ped_days", 1095))

    if coverage_days < initial_wait and not packet.is_accidental_emergency:
        if not waive_waiting:
            blocked = True
        findings.append(
            EligibilityFinding(
                code="INITIAL_30D_WAIT",
                severity="warning" if waive_waiting else "blocker",
                clause_citation="Policy Clause 4.1 — 30-Day Initial Waiting Period",
                message=f"Non-accidental admission at {coverage_days} days tenure (< {initial_wait}-day waiting period).",
            )
        )

    spec_prefixes: list[str] = policy.get("specific_illness_icd10_prefixes", [])
    for diag in packet.diagnoses:
        code_upper = diag.icd10_code.upper().strip()
        if any(code_upper.startswith(pref.upper()) for pref in spec_prefixes):
            if coverage_days < specific_wait:
                if not waive_waiting:
                    blocked = True
                findings.append(
                    EligibilityFinding(
                        code="SPECIFIC_2YR_WAIT",
                        severity="warning" if waive_waiting else "blocker",
                        clause_citation=f"Policy Clause 4.2 — 24-Month Specific Illness Waiting Period ({diag.icd10_code})",
                        message=(
                            f"Diagnosis '{diag.description}' ({diag.icd10_code}) requires {specific_wait} days continuous coverage; "
                            f"current policy tenure is {coverage_days} days."
                        ),
                    )
                )

    pmh_text = f"{packet.past_medical_history_notes or ''} {packet.symptom_onset_notes or ''}".lower()
    ped_markers = ["yr", "year", "years", "18 months", "24 months", "k/c/o", "known case"]
    if coverage_days < ped_wait and any(m in pmh_text for m in ped_markers):
        findings.append(
            EligibilityFinding(
                code="PED_3YR_REVIEW",
                severity="warning",
                clause_citation="Policy Clause 4.3 — Pre-Existing Disease (PED) 36-Month Waiting Period",
                message=(
                    f"Clinical notes mention chronic/prior history while policy tenure ({coverage_days} days) is under "
                    f"the {ped_wait}-day PED threshold. Flagged for mandatory adjudicator review."
                ),
            )
        )

    return blocked, findings


def run_deterministic_waterfall(
    packet: ExtractedClaimPacket,
    classified_items: list[ClassifiedLineItem],
    policy: dict,
    hospital: dict,
    claim_stage: ClaimStage = ClaimStage.FINAL_DISCHARGE,
    overrides: Optional[OverrideState] = None,
) -> WaterfallSummary:
    t0 = time.perf_counter()
    ov = overrides or OverrideState()
    irdai_master = load_irdai_master()

    base_si = float(policy["base_sum_insured"])
    avail_si = float(policy.get("available_sum_insured", base_si))

    consumables_rider = (
        ov.consumables_rider_override
        if ov.consumables_rider_override is not None
        else bool(policy.get("consumables_rider_active", False))
    )

    room_rule = policy.get("room_rent_rule", {})
    icu_rule = policy.get("icu_rent_rule", {})
    eligible_room_cap = (
        float(ov.room_limit_override)
        if ov.room_limit_override is not None
        else _compute_daily_cap(room_rule, base_si)
    )
    eligible_icu_cap = _compute_daily_cap(icu_rule, base_si)

    # Determine actual daily room rent from packet or room rent line items
    actual_room_rent = float(packet.actual_daily_room_rent or 0.0)
    if actual_room_rent <= 0:
        for it in classified_items:
            eff_b = ov.bucket_overrides.get(it.line_id, it.bucket)
            if eff_b == LineItemBucket.PAYABLE_ROOM_RENT and it.unit_rate > 0:
                actual_room_rent = float(it.unit_rate)
                break

    if actual_room_rent > eligible_room_cap and actual_room_rent > 0:
        room_ratio = round(eligible_room_cap / actual_room_rent, 6)
    else:
        room_ratio = 1.0
    prop_deduction_pct = round((1.0 - room_ratio) * 100.0, 2)

    blocked, elig_findings = evaluate_policy_eligibility(
        packet, policy, waive_waiting=ov.waive_waiting_period
    )

    soc_caps: dict = hospital.get("soc_unit_caps", {})
    unbundled_keys: dict = hospital.get("unbundled_room_or_package_keys", {})
    duplicate_keys: set[str] = set(hospital.get("duplicate_check_keys", []))
    seen_day_keys: set[tuple[str, str]] = set()

    adjudicated_rows: list[AdjudicatedLineItem] = []
    gross_total = 0.0
    step1_total = 0.0
    step2_total = 0.0
    step3_total = 0.0
    amber_count = 0

    for item in classified_items:
        gross = round(float(item.total_amount), 2)
        gross_total = round(gross_total + gross, 2)
        effective_bucket = ov.bucket_overrides.get(item.line_id, item.bucket)
        line_action = ov.line_overrides.get(item.line_id)

        if item.needs_human_review and line_action is None and item.line_id not in ov.bucket_overrides:
            amber_count += 1

        reasons: list[LineDeductionBreakdown] = []
        remaining = gross
        d_irdai = 0.0
        d_tariff = 0.0
        d_prop = 0.0
        override_note: Optional[str] = None

        if line_action == OverrideAction.FORCE_NON_PAYABLE:
            d_irdai = remaining
            remaining = 0.0
            override_note = "Human Override: Forced Non-Payable"
            reasons.append(
                LineDeductionBreakdown(
                    step=1,
                    rule_code="HUMAN_OVERRIDE_DEDUCT",
                    clause_citation="TPA Adjudicator Manual Override",
                    explanation="Marked non-payable by human adjudicator during review.",
                    deducted_amount=d_irdai,
                )
            )
        elif line_action == OverrideAction.FORCE_PAYABLE:
            override_note = "Human Override: Forced Payable (Exempt from IRDAI/Tariff/Room cuts)"
        else:
            # --- STEP 1: IRDAI Non-Payable Lists I-IV ---
            if effective_bucket in (
                LineItemBucket.IRDAI_LIST_2_ROOM_SUBSUMED,
                LineItemBucket.IRDAI_LIST_3_PROCEDURE_SUBSUMED,
                LineItemBucket.IRDAI_LIST_4_TREATMENT_SUBSUMED,
            ):
                list_meta = irdai_master["lists"][effective_bucket.value]
                d_irdai = remaining
                remaining = 0.0
                reasons.append(
                    LineDeductionBreakdown(
                        step=1,
                        rule_code=effective_bucket.value.upper(),
                        clause_citation=list_meta["clause_citation"],
                        explanation=f"{list_meta['title']} ({item.irdai_matched_term or item.raw_description}).",
                        deducted_amount=d_irdai,
                    )
                )
            elif effective_bucket == LineItemBucket.IRDAI_LIST_1_OPTIONAL:
                list_meta = irdai_master["lists"]["irdai_list_1_optional"]
                if not consumables_rider:
                    d_irdai = remaining
                    remaining = 0.0
                    reasons.append(
                        LineDeductionBreakdown(
                            step=1,
                            rule_code="IRDAI_LIST_1_NO_RIDER",
                            clause_citation=list_meta["clause_citation"],
                            explanation="Optional consumable deducted because Policy Consumables Rider is OFF.",
                            deducted_amount=d_irdai,
                        )
                    )

            # --- STEP 2: Duplicate Billing, Package Unbundling & Hospital SOC Tariff Variance ---
            std_key = (item.standardized_key or "").upper().strip()
            bill_day = (item.billing_date or "STAY").strip()

            if remaining > 0 and ov.tariff_check_enabled and std_key:
                # 2a. Duplicate same-day diagnostic check
                if std_key in duplicate_keys:
                    sig = (std_key, bill_day)
                    if sig in seen_day_keys:
                        d_tariff = round(d_tariff + remaining, 2)
                        reasons.append(
                            LineDeductionBreakdown(
                                step=2,
                                rule_code="DUPLICATE_SAME_DAY_BILLING",
                                clause_citation="IRDAI Billing Audit Standard — Duplicate Charge Disallowance",
                                explanation=f"Duplicate '{std_key}' billed again on {bill_day} without repeat clinical order.",
                                deducted_amount=remaining,
                            )
                        )
                        remaining = 0.0
                    else:
                        seen_day_keys.add(sig)

                # 2b. Package / Room Unbundling check
                if remaining > 0 and std_key in unbundled_keys:
                    reasons.append(
                        LineDeductionBreakdown(
                            step=2,
                            rule_code="PPN_UNBUNDLED_ITEM",
                            clause_citation=hospital.get("clause_citation", "Hospital Network MoU"),
                            explanation=unbundled_keys[std_key],
                            deducted_amount=remaining,
                        )
                    )
                    d_tariff = round(d_tariff + remaining, 2)
                    remaining = 0.0

                # 2c. SOC Agreed Rate Cap check
                if remaining > 0 and std_key in soc_caps:
                    agreed_unit = float(soc_caps[std_key]["agreed_rate"])
                    qty = max(1.0, float(item.quantity or 1.0))
                    max_allowed = round(agreed_unit * qty, 2)
                    if remaining > max_allowed:
                        excess = round(remaining - max_allowed, 2)
                        d_tariff = round(d_tariff + excess, 2)
                        remaining = max_allowed
                        reasons.append(
                            LineDeductionBreakdown(
                                step=2,
                                rule_code="HOSPITAL_SOC_TARIFF_EXCESS",
                                clause_citation=hospital.get("clause_citation", "Hospital SOC Schedule"),
                                explanation=(
                                    f"Billed ₹{item.unit_rate:,.0f}/unit exceeds agreed network SOC tariff "
                                    f"₹{agreed_unit:,.0f}/unit ({soc_caps[std_key]['name']})."
                                ),
                                deducted_amount=excess,
                            )
                        )

            # --- STEP 3: Room-Rent Excess & Proportionate Deduction ---
            if remaining > 0:
                if effective_bucket == LineItemBucket.PAYABLE_ROOM_RENT:
                    qty_days = max(1.0, float(item.quantity or packet.ward_days or 1.0))
                    max_room = round(eligible_room_cap * qty_days, 2)
                    if remaining > max_room:
                        excess_rm = round(remaining - max_room, 2)
                        d_prop = excess_rm
                        remaining = max_room
                        reasons.append(
                            LineDeductionBreakdown(
                                step=3,
                                rule_code="ROOM_RENT_CAP_EXCESS",
                                clause_citation=room_rule.get("clause_citation", "Policy Clause 2.1"),
                                explanation=(
                                    f"Occupied room ₹{actual_room_rent:,.0f}/day exceeds policy room cap "
                                    f"₹{eligible_room_cap:,.0f}/day across {qty_days:g} day(s)."
                                ),
                                deducted_amount=excess_rm,
                            )
                        )
                elif effective_bucket == LineItemBucket.PAYABLE_ICU_RENT:
                    qty_icu = max(1.0, float(item.quantity or packet.icu_days or 1.0))
                    max_icu = round(eligible_icu_cap * qty_icu, 2)
                    if remaining > max_icu:
                        excess_icu = round(remaining - max_icu, 2)
                        d_prop = excess_icu
                        remaining = max_icu
                        reasons.append(
                            LineDeductionBreakdown(
                                step=3,
                                rule_code="ICU_RENT_CAP_EXCESS",
                                clause_citation=icu_rule.get("clause_citation", "Policy Clause 2.2"),
                                explanation=f"ICU rent exceeds ₹{eligible_icu_cap:,.0f}/day cap.",
                                deducted_amount=excess_icu,
                            )
                        )
                elif effective_bucket == LineItemBucket.PAYABLE_ASSOCIATED_MEDICAL and room_ratio < 1.0:
                    prop_cut = round(remaining * (1.0 - room_ratio), 2)
                    d_prop = prop_cut
                    remaining = round(remaining - prop_cut, 2)
                    reasons.append(
                        LineDeductionBreakdown(
                            step=3,
                            rule_code="PROPORTIONATE_ASSOCIATED_MEDICAL",
                            clause_citation=room_rule.get("clause_citation", "Policy Clause 2.1(b)"),
                            explanation=(
                                f"Proportionate deduction of {prop_deduction_pct:.1f}% applied to associated medical charge "
                                f"(Eligible Room ₹{eligible_room_cap:,.0f} / Actual ₹{actual_room_rent:,.0f})."
                            ),
                            deducted_amount=prop_cut,
                        )
                    )
                # Note: PAYABLE_PHARMACY_IMPLANT and Consumables-covered LIST_1 are strictly EXEMPT from Step 3!

        step1_total = round(step1_total + d_irdai, 2)
        step2_total = round(step2_total + d_tariff, 2)
        step3_total = round(step3_total + d_prop, 2)

        adjudicated_rows.append(
            AdjudicatedLineItem(
                **item.model_dump(),
                gross_amount=gross,
                irdai_deduction=d_irdai,
                leakage_or_tariff_deduction=d_tariff,
                room_or_proportionate_deduction=d_prop,
                admissible_before_caps=remaining,
                deduction_reasons=reasons,
                override_applied=override_note,
            )
        )

    subtotal = round(sum(r.admissible_before_caps for r in adjudicated_rows), 2)

    # --- STEP 4: Disease / Procedure Sub-Limits (ICD-10 Prefix Match) ---
    sublimits: dict = policy.get("disease_sublimits", {})
    step4_sublimit_cut = 0.0
    applied_sublimit_name: Optional[str] = None
    for diag in packet.diagnoses:
        code_up = diag.icd10_code.upper().strip()
        for prefix, srule in sublimits.items():
            if code_up.startswith(prefix.upper()):
                cap_amt = float(srule["cap"])
                applied_sublimit_name = f"{srule['name']} (₹{cap_amt:,.0f})"
                if subtotal > cap_amt:
                    step4_sublimit_cut = round(subtotal - cap_amt, 2)
                break
        if applied_sublimit_name:
            break

    after_sublimit = round(subtotal - step4_sublimit_cut, 2)

    # --- STEP 5: Voluntary Deductible & Co-Payment % ---
    deductible = min(after_sublimit, float(policy.get("voluntary_deductible", 0.0)))
    after_deductible = round(after_sublimit - deductible, 2)

    copay_pct = max(
        float(policy.get("age_copay_pct", 0.0)),
        float(policy.get("zone_copay_pct", 0.0)),
    )
    step5_copay_cut = round(after_deductible * copay_pct, 2)
    after_copay = round(after_deductible - step5_copay_cut, 2)

    # --- STEP 6 & 7: Sum Insured Cap & Eligibility Gate ---
    step6_si_cut = 0.0
    if after_copay > avail_si:
        step6_si_cut = round(after_copay - avail_si, 2)
    net_payable_if_eligible = round(after_copay - step6_si_cut, 2)

    final_net_payable = 0.0 if blocked else net_payable_if_eligible
    out_of_pocket = round(gross_total - final_net_payable, 2)

    preauth_delta = (
        round(gross_total - float(packet.preauth_approved_reserve), 2)
        if packet.preauth_approved_reserve is not None
        else None
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    return WaterfallSummary(
        claim_stage=claim_stage,
        irdai_sla_minutes=IRDAI_SLA_MINUTES.get(claim_stage.value, 180),
        policy_id=policy["policy_id"],
        policy_name=policy["policy_name"],
        hospital_id=hospital["hospital_id"],
        hospital_name=hospital["hospital_name"],
        consumables_rider_active=consumables_rider,
        eligible_daily_room_limit=eligible_room_cap,
        eligible_daily_icu_limit=eligible_icu_cap,
        actual_daily_room_rent=actual_room_rent,
        room_proportionate_ratio=room_ratio,
        room_proportionate_deduction_pct=prop_deduction_pct,
        gross_billed_amount=gross_total,
        preauth_approved_reserve=packet.preauth_approved_reserve,
        preauth_vs_final_delta=preauth_delta,
        step1_irdai_non_payable_deduction=step1_total,
        step2_duplicate_unbundling_tariff_deduction=step2_total,
        step3_room_and_proportionate_deduction=step3_total,
        subtotal_after_line_deductions=subtotal,
        step4_disease_sublimit_deduction=step4_sublimit_cut,
        applied_sublimit_name=applied_sublimit_name,
        step5_voluntary_deductible=deductible,
        step5_copay_pct=round(copay_pct * 100.0, 2),
        step5_copay_deduction=step5_copay_cut,
        step6_sum_insured_cap_deduction=step6_si_cut,
        available_sum_insured=avail_si,
        net_admissible_payable=final_net_payable,
        patient_out_of_pocket=out_of_pocket,
        eligibility_blocked=blocked,
        eligibility_findings=elig_findings,
        adjudicated_items=adjudicated_rows,
        amber_review_count=amber_count,
        calculation_ms=elapsed_ms,
    )

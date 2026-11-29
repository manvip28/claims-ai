/**
 * 0ms Client-Side Deterministic Waterfall Mirror (`frontend/lib/adjudicator.ts`).
 * Mirrors `backend/engine/calculator.py` so toggling Consumables Rider ON/OFF,
 * adjusting Room Rent Cap, waiving a waiting period, or overriding any line item
 * recalculates Net Admissible Payable & Patient Out-of-Pocket in 0ms in the UI!
 */

import {
  AdjudicatedLineItem,
  ClassifiedLineItem,
  ExtractedClaimPacket,
  LineDeductionBreakdown,
  OverrideState,
  WaterfallSummary,
} from "./types";

function computeDailyCap(rule: any, baseSi: number): number {
  const mode = rule?.mode || "fixed_cap";
  if (mode === "at_actuals") return 1e9;
  if (mode === "percent_of_si") {
    const pctVal = Math.round(baseSi * Number(rule?.percent ?? 0.01) * 100) / 100;
    return rule?.daily_cap ? Math.min(pctVal, Number(rule.daily_cap)) : pctVal;
  }
  return Number(rule?.daily_cap ?? 5000);
}

export function recalculateWaterfallClientSide(
  baseWaterfall: WaterfallSummary,
  packet: ExtractedClaimPacket,
  classifiedItems: ClassifiedLineItem[],
  policy: Record<string, any>,
  hospital: Record<string, any>,
  overrides: OverrideState
): WaterfallSummary {
  const t0 = performance.now();
  const baseSi = Number(policy.base_sum_insured ?? 500000);
  const availSi = Number(policy.available_sum_insured ?? baseSi);

  const consumablesRider =
    overrides.consumables_rider_override !== null
      ? overrides.consumables_rider_override
      : Boolean(policy.consumables_rider_active);

  const eligibleRoomCap =
    overrides.room_limit_override !== null
      ? Number(overrides.room_limit_override)
      : computeDailyCap(policy.room_rent_rule, baseSi);

  const eligibleIcuCap = computeDailyCap(policy.icu_rent_rule, baseSi);

  let actualRoomRent = Number(packet.actual_daily_room_rent || 0);
  if (actualRoomRent <= 0) {
    const rmItem = classifiedItems.find(
      (i) => (overrides.bucket_overrides[i.line_id] || i.bucket) === "payable_room_rent"
    );
    if (rmItem) actualRoomRent = rmItem.unit_rate;
  }

  const roomRatio =
    actualRoomRent > eligibleRoomCap && actualRoomRent > 0
      ? Number((eligibleRoomCap / actualRoomRent).toFixed(6))
      : 1.0;
  const propPct = Number(((1.0 - roomRatio) * 100).toFixed(2));

  const socCaps = hospital.soc_unit_caps || {};
  const unbundledKeys = hospital.unbundled_room_or_package_keys || {};
  const duplicateSet = new Set<string>(hospital.duplicate_check_keys || []);
  const seenDayKeys = new Set<string>();

  let grossTotal = 0;
  let step1Total = 0;
  let step2Total = 0;
  let step3Total = 0;
  let amberCount = 0;

  const adjudicated: AdjudicatedLineItem[] = classifiedItems.map((item) => {
    const gross = Number(item.total_amount.toFixed(2));
    grossTotal = Number((grossTotal + gross).toFixed(2));

    const effBucket = overrides.bucket_overrides[item.line_id] || item.bucket;
    const lineAction = overrides.line_overrides[item.line_id];

    if (item.needs_human_review && !lineAction && !overrides.bucket_overrides[item.line_id]) {
      amberCount += 1;
    }

    const reasons: LineDeductionBreakdown[] = [];
    let remaining = gross;
    let dIrdai = 0;
    let dTariff = 0;
    let dProp = 0;
    let overrideNote: string | null = null;

    if (lineAction === "force_non_payable") {
      dIrdai = remaining;
      remaining = 0;
      overrideNote = "Human Override: Forced Non-Payable";
      reasons.push({
        step: 1,
        rule_code: "HUMAN_OVERRIDE_DEDUCT",
        clause_citation: "TPA Adjudicator Manual Override",
        explanation: "Marked non-payable by adjudicator.",
        deducted_amount: dIrdai,
      });
    } else if (lineAction === "force_payable") {
      overrideNote = "Human Override: Forced Payable";
    } else {
      if (
        effBucket === "irdai_list_2_room_subsumed" ||
        effBucket === "irdai_list_3_procedure_subsumed" ||
        effBucket === "irdai_list_4_treatment_subsumed"
      ) {
        dIrdai = remaining;
        remaining = 0;
        reasons.push({
          step: 1,
          rule_code: effBucket.toUpperCase(),
          clause_citation: `IRDAI Non-Payable Annexure I (${effBucket.replaceAll("_", " ")})`,
          explanation: `Subsumed non-medical item (${item.irdai_matched_term || item.raw_description}).`,
          deducted_amount: dIrdai,
        });
      } else if (effBucket === "irdai_list_1_optional" && !consumablesRider) {
        dIrdai = remaining;
        remaining = 0;
        reasons.push({
          step: 1,
          rule_code: "IRDAI_LIST_1_NO_RIDER",
          clause_citation: "IRDAI Annexure I, List I (Consumables Rider OFF)",
          explanation: "Optional consumable deducted because Consumables Cover Rider is OFF.",
          deducted_amount: dIrdai,
        });
      }

      const stdKey = (item.standardized_key || "").toUpperCase().trim();
      const billDay = (item.billing_date || "STAY").trim();

      if (remaining > 0 && overrides.tariff_check_enabled && stdKey) {
        if (duplicateSet.has(stdKey)) {
          const sig = `${stdKey}::${billDay}`;
          if (seenDayKeys.has(sig)) {
            dTariff = Number((dTariff + remaining).toFixed(2));
            reasons.push({
              step: 2,
              rule_code: "DUPLICATE_SAME_DAY_BILLING",
              clause_citation: "IRDAI Billing Audit Standard — Duplicate Charge",
              explanation: `Duplicate '${stdKey}' billed on ${billDay}.`,
              deducted_amount: remaining,
            });
            remaining = 0;
          } else {
            seenDayKeys.add(sig);
          }
        }

        if (remaining > 0 && unbundledKeys[stdKey]) {
          dTariff = Number((dTariff + remaining).toFixed(2));
          reasons.push({
            step: 2,
            rule_code: "PPN_UNBUNDLED_ITEM",
            clause_citation: hospital.clause_citation || "Hospital Network MoU",
            explanation: unbundledKeys[stdKey],
            deducted_amount: remaining,
          });
          remaining = 0;
        }

        if (remaining > 0 && socCaps[stdKey]) {
          const agreed = Number(socCaps[stdKey].agreed_rate);
          const qty = Math.max(1, Number(item.quantity || 1));
          const maxAllowed = Number((agreed * qty).toFixed(2));
          if (remaining > maxAllowed) {
            const excess = Number((remaining - maxAllowed).toFixed(2));
            dTariff = Number((dTariff + excess).toFixed(2));
            remaining = maxAllowed;
            reasons.push({
              step: 2,
              rule_code: "HOSPITAL_SOC_TARIFF_EXCESS",
              clause_citation: hospital.clause_citation || "Hospital SOC Schedule",
              explanation: `Exceeds agreed SOC rate ₹${agreed.toLocaleString("en-IN")}/unit.`,
              deducted_amount: excess,
            });
          }
        }
      }

      if (remaining > 0) {
        if (effBucket === "payable_room_rent") {
          const qtyDays = Math.max(1, Number(item.quantity || packet.ward_days || 1));
          const maxRoom = Number((eligibleRoomCap * qtyDays).toFixed(2));
          if (remaining > maxRoom) {
            const excessRm = Number((remaining - maxRoom).toFixed(2));
            dProp = excessRm;
            remaining = maxRoom;
            reasons.push({
              step: 3,
              rule_code: "ROOM_RENT_CAP_EXCESS",
              clause_citation: "Policy Clause 2.1(a) — Room Rent Cap",
              explanation: `Exceeds ₹${eligibleRoomCap.toLocaleString("en-IN")}/day limit.`,
              deducted_amount: excessRm,
            });
          }
        } else if (effBucket === "payable_icu_rent") {
          const qtyIcu = Math.max(1, Number(item.quantity || packet.icu_days || 1));
          const maxIcu = Number((eligibleIcuCap * qtyIcu).toFixed(2));
          if (remaining > maxIcu) {
            const excessIcu = Number((remaining - maxIcu).toFixed(2));
            dProp = excessIcu;
            remaining = maxIcu;
            reasons.push({
              step: 3,
              rule_code: "ICU_RENT_CAP_EXCESS",
              clause_citation: "Policy Clause 2.2 — ICU Cap",
              explanation: `Exceeds ₹${eligibleIcuCap.toLocaleString("en-IN")}/day ICU limit.`,
              deducted_amount: excessIcu,
            });
          }
        } else if (effBucket === "payable_associated_medical" && roomRatio < 1.0) {
          const propCut = Number((remaining * (1.0 - roomRatio)).toFixed(2));
          dProp = propCut;
          remaining = Number((remaining - propCut).toFixed(2));
          reasons.push({
            step: 3,
            rule_code: "PROPORTIONATE_ASSOCIATED_MEDICAL",
            clause_citation: "Policy Clause 2.1(b) — Proportionate Deduction",
            explanation: `${propPct}% proportionate deduction on associated medical charge.`,
            deducted_amount: propCut,
          });
        }
      }
    }

    step1Total = Number((step1Total + dIrdai).toFixed(2));
    step2Total = Number((step2Total + dTariff).toFixed(2));
    step3Total = Number((step3Total + dProp).toFixed(2));

    return {
      ...item,
      bucket: effBucket,
      gross_amount: gross,
      irdai_deduction: dIrdai,
      leakage_or_tariff_deduction: dTariff,
      room_or_proportionate_deduction: dProp,
      admissible_before_caps: remaining,
      deduction_reasons: reasons,
      override_applied: overrideNote,
    };
  });

  const subtotal = Number(
    adjudicated.reduce((acc, r) => acc + r.admissible_before_caps, 0).toFixed(2)
  );

  let step4Sublimit = 0;
  let appliedSublimitName: string | null = null;
  const sublimits = policy.disease_sublimits || {};
  for (const diag of packet.diagnoses || []) {
    const codeUp = (diag.icd10_code || "").toUpperCase();
    for (const [prefix, srule] of Object.entries<any>(sublimits)) {
      if (codeUp.startsWith(prefix.toUpperCase())) {
        const capAmt = Number(srule.cap);
        appliedSublimitName = `${srule.name} (₹${capAmt.toLocaleString("en-IN")})`;
        if (subtotal > capAmt) {
          step4Sublimit = Number((subtotal - capAmt).toFixed(2));
        }
        break;
      }
    }
    if (appliedSublimitName) break;
  }

  const afterSublimit = Number((subtotal - step4Sublimit).toFixed(2));
  const deductible = Math.min(afterSublimit, Number(policy.voluntary_deductible ?? 0));
  const afterDeductible = Number((afterSublimit - deductible).toFixed(2));
  const copayPct = Math.max(Number(policy.age_copay_pct ?? 0), Number(policy.zone_copay_pct ?? 0));
  const step5Copay = Number((afterDeductible * copayPct).toFixed(2));
  const afterCopay = Number((afterDeductible - step5Copay).toFixed(2));
  const step6SiCut = afterCopay > availSi ? Number((afterCopay - availSi).toFixed(2)) : 0;
  const netIfEligible = Number((afterCopay - step6SiCut).toFixed(2));

  const hasPolicyInactiveBlocker = (baseWaterfall.eligibility_findings || []).some(
    (f) => f.code === "POLICY_INACTIVE" && f.severity === "blocker"
  );
  const blocked = overrides.waive_waiting_period
    ? hasPolicyInactiveBlocker
    : baseWaterfall.eligibility_blocked;
  const finalPayable = blocked ? 0 : netIfEligible;
  const outOfPocket = Number((grossTotal - finalPayable).toFixed(2));

  return {
    ...baseWaterfall,
    consumables_rider_active: consumablesRider,
    eligible_daily_room_limit: eligibleRoomCap,
    eligible_daily_icu_limit: eligibleIcuCap,
    actual_daily_room_rent: actualRoomRent,
    room_proportionate_ratio: roomRatio,
    room_proportionate_deduction_pct: propPct,
    gross_billed_amount: grossTotal,
    step1_irdai_non_payable_deduction: step1Total,
    step2_duplicate_unbundling_tariff_deduction: step2Total,
    step3_room_and_proportionate_deduction: step3Total,
    subtotal_after_line_deductions: subtotal,
    step4_disease_sublimit_deduction: step4Sublimit,
    applied_sublimit_name: appliedSublimitName,
    step5_voluntary_deductible: deductible,
    step5_copay_pct: Number((copayPct * 100).toFixed(2)),
    step5_copay_deduction: step5Copay,
    step6_sum_insured_cap_deduction: step6SiCut,
    net_admissible_payable: finalPayable,
    patient_out_of_pocket: outOfPocket,
    eligibility_blocked: blocked,
    adjudicated_items: adjudicated,
    amber_review_count: amberCount,
    calculation_ms: Number((performance.now() - t0).toFixed(2)),
  };
}

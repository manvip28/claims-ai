export type ClaimStage = "pre_auth" | "enhancement" | "query_loop" | "final_discharge";

export type LineItemBucket =
  | "irdai_list_1_optional"
  | "irdai_list_2_room_subsumed"
  | "irdai_list_3_procedure_subsumed"
  | "irdai_list_4_treatment_subsumed"
  | "payable_room_rent"
  | "payable_icu_rent"
  | "payable_associated_medical"
  | "payable_pharmacy_implant"
  | "other";

export interface DecisionBinaryAnswer {
  probability_yes: number;
  confidence: number;
}

export interface PacketTriageGate {
  has_discharge_summary: DecisionBinaryAnswer;
  has_itemized_bill: DecisionBinaryAnswer;
  has_diagnostic_proof: DecisionBinaryAnswer;
  has_implant_invoice: DecisionBinaryAnswer;
  has_clinical_notes: DecisionBinaryAnswer;
  ped_waiting_risk_score: number;
  ped_waiting_risk_confidence: number;
  triage_route: string;
  triage_route_confidence: number;
  escalate_to_deep_audit: boolean;
  latency_ms: number;
}

export interface PageIndexEntry {
  page_number: number;
  doc_type: string;
  title: string;
  summary: string;
}

export interface EvidenceAnchor {
  page_number: number;
  box_2d: number[];
  quoted_text: string;
}

export interface DiagnosisEntry {
  description: string;
  icd10_code: string;
  is_primary: boolean;
  is_surgical: boolean;
  procedure_code?: string | null;
  evidence?: EvidenceAnchor | null;
}

export interface ClassifiedLineItem {
  line_id: string;
  raw_description: string;
  standardized_key?: string | null;
  billing_date?: string | null;
  quantity: number;
  unit_rate: number;
  total_amount: number;
  source_page: number;
  box_2d: number[];
  bucket: LineItemBucket;
  confidence: number;
  needs_human_review: boolean;
  irdai_matched_term?: string | null;
}

export interface ExtractedClaimPacket {
  patient_name: string;
  patient_age: number;
  patient_gender: string;
  uhid?: string | null;
  hospital_name: string;
  hospital_id: string;
  policy_id: string;
  admission_date: string;
  discharge_date: string;
  length_of_stay_days: number;
  ward_days: number;
  icu_days: number;
  room_category_occupied: string;
  actual_daily_room_rent: number;
  actual_daily_icu_rent: number;
  is_accidental_emergency: boolean;
  preauth_approved_reserve?: number | null;
  symptom_onset_notes?: string | null;
  past_medical_history_notes?: string | null;
  ped_evidence?: EvidenceAnchor | null;
  diagnoses: DiagnosisEntry[];
  procedures_performed: string[];
  page_index: PageIndexEntry[];
  extraction_latency_ms: number;
}

export interface LineDeductionBreakdown {
  step: number;
  rule_code: string;
  clause_citation: string;
  explanation: string;
  deducted_amount: number;
}

export interface AdjudicatedLineItem extends ClassifiedLineItem {
  gross_amount: number;
  irdai_deduction: number;
  leakage_or_tariff_deduction: number;
  room_or_proportionate_deduction: number;
  admissible_before_caps: number;
  deduction_reasons: LineDeductionBreakdown[];
  override_applied?: string | null;
}

export interface EligibilityFinding {
  code: string;
  severity: "blocker" | "warning" | "pass";
  clause_citation: string;
  message: string;
}

export interface WaterfallSummary {
  claim_stage: ClaimStage;
  irdai_sla_minutes: number;
  policy_id: string;
  policy_name: string;
  hospital_id: string;
  hospital_name: string;
  consumables_rider_active: boolean;
  eligible_daily_room_limit: number;
  eligible_daily_icu_limit: number;
  actual_daily_room_rent: number;
  room_proportionate_ratio: number;
  room_proportionate_deduction_pct: number;
  gross_billed_amount: number;
  preauth_approved_reserve?: number | null;
  preauth_vs_final_delta?: number | null;
  step1_irdai_non_payable_deduction: number;
  step2_duplicate_unbundling_tariff_deduction: number;
  step3_room_and_proportionate_deduction: number;
  subtotal_after_line_deductions: number;
  step4_disease_sublimit_deduction: number;
  applied_sublimit_name?: string | null;
  step5_voluntary_deductible: number;
  step5_copay_pct: number;
  step5_copay_deduction: number;
  step6_sum_insured_cap_deduction: number;
  available_sum_insured: number;
  net_admissible_payable: number;
  patient_out_of_pocket: number;
  eligibility_blocked: boolean;
  eligibility_findings: EligibilityFinding[];
  adjudicated_items: AdjudicatedLineItem[];
  amber_review_count: number;
  calculation_ms: number;
}

export type OverrideAction = "force_payable" | "force_non_payable";

export interface OverrideState {
  consumables_rider_override: boolean | null;
  room_limit_override: number | null;
  tariff_check_enabled: boolean;
  waive_waiting_period: boolean;
  line_overrides: Record<string, OverrideAction>;
  bucket_overrides: Record<string, LineItemBucket>;
  adjudicator_notes: string;
}

export interface ClinicalDiscrepancy {
  category: string;
  severity: "critical" | "warning" | "info";
  title: string;
  detail: string;
  clause_citation: string;
  evidence?: EvidenceAnchor | null;
}

export interface ClinicalAuditReport {
  recommended_disposition: string;
  executive_clinical_summary: string;
  discrepancies: ClinicalDiscrepancy[];
  missing_documents_checklist: string[];
  draft_approval_memo: string;
  draft_hospital_query_letter: string;
  patient_summary_english: string;
  patient_summary_hindi: string;
  interaction_id?: string | null;
  audit_latency_ms: number;
}

export interface PolicyRedFlag {
  flag_id: string;
  severity: "critical" | "watchout" | "good";
  title: string;
  what_it_means_for_customer: string;
  financial_impact_example: string;
  clause_citation: string;
  evidence?: EvidenceAnchor | null;
}

export interface WaitingPeriodMilestone {
  milestone_name: string;
  duration_months: number;
  unlock_date: string;
  is_cleared: boolean;
  covered_conditions: string;
}

export interface PolicyXRayReport {
  audit_id: string;
  policy_id: string;
  policy_name: string;
  insurer: string;
  base_sum_insured: number;
  policy_friendliness_score: number;
  decision_flags: Record<string, DecisionBinaryAnswer>;
  extracted_policy_rules: Record<string, unknown>;
  red_flags: PolicyRedFlag[];
  waiting_period_timeline: WaitingPeriodMilestone[];
  summary_english: string;
  summary_hindi: string;
  latency_ms: number;
}

"""Typed Pydantic contracts for multi-document extraction, Decisions API gates,
the 7-step deterministic financial waterfall, and human-in-the-loop overrides.
"""

from __future__ import annotations

from datetime import date
from enum import Enum
from typing import Literal, Optional
from pydantic import BaseModel, Field


class ClaimStage(str, Enum):
    PRE_AUTH = "pre_auth"
    ENHANCEMENT = "enhancement"
    QUERY_LOOP = "query_loop"
    FINAL_DISCHARGE = "final_discharge"


class DocType(str, Enum):
    DOC_PREAUTH = "DOC_PREAUTH"
    DOC_CLINICAL_NOTES = "DOC_CLINICAL_NOTES"
    DOC_LAB_RADIOLOGY = "DOC_LAB_RADIOLOGY"
    DOC_OT_NOTES = "DOC_OT_NOTES"
    DOC_DISCHARGE = "DOC_DISCHARGE"
    DOC_BILL_SUMMARY = "DOC_BILL_SUMMARY"
    DOC_PHARMACY_IMPLANT = "DOC_PHARMACY_IMPLANT"
    DOC_OTHER = "DOC_OTHER"


class LineItemBucket(str, Enum):
    IRDAI_LIST_1_OPTIONAL = "irdai_list_1_optional"
    IRDAI_LIST_2_ROOM_SUBSUMED = "irdai_list_2_room_subsumed"
    IRDAI_LIST_3_PROCEDURE_SUBSUMED = "irdai_list_3_procedure_subsumed"
    IRDAI_LIST_4_TREATMENT_SUBSUMED = "irdai_list_4_treatment_subsumed"
    PAYABLE_ROOM_RENT = "payable_room_rent"
    PAYABLE_ICU_RENT = "payable_icu_rent"
    PAYABLE_ASSOCIATED_MEDICAL = "payable_associated_medical"
    PAYABLE_PHARMACY_IMPLANT = "payable_pharmacy_implant"
    OTHER = "other"


# --- Stage 1: Gemini Decision 1 Multimodal Packet Triage Gate ---

class DecisionBinaryAnswer(BaseModel):
    probability_yes: float = Field(ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)


class PacketTriageGate(BaseModel):
    has_discharge_summary: DecisionBinaryAnswer
    has_itemized_bill: DecisionBinaryAnswer
    has_diagnostic_proof: DecisionBinaryAnswer
    has_implant_invoice: DecisionBinaryAnswer
    has_clinical_notes: DecisionBinaryAnswer
    ped_waiting_risk_score: float = Field(ge=0.0, le=2.0)
    ped_waiting_risk_confidence: float = Field(ge=0.0, le=1.0)
    triage_route: Literal[
        "fast_track_adjudication",
        "deep_clinical_audit",
        "query_missing_documents",
        "other",
    ]
    triage_route_confidence: float = Field(ge=0.0, le=1.0)
    escalate_to_deep_audit: bool = False
    latency_ms: int = 0


# --- Stage 2: Gemini 4 Hydrogen Native Multimodal Extraction ---

class PageIndexEntry(BaseModel):
    page_number: int = Field(ge=1)
    doc_type: DocType
    title: str
    summary: str


class EvidenceAnchor(BaseModel):
    page_number: int = Field(ge=1)
    box_2d: list[int] = Field(
        default_factory=lambda: [0, 0, 1000, 1000],
        description="[y_min, x_min, y_max, x_max] normalized 0..1000",
    )
    quoted_text: str = ""


class DiagnosisEntry(BaseModel):
    description: str
    icd10_code: str
    is_primary: bool = True
    is_surgical: bool = False
    procedure_code: Optional[str] = None
    evidence: Optional[EvidenceAnchor] = None


class ExtractedLineItem(BaseModel):
    line_id: str
    raw_description: str
    standardized_key: Optional[str] = Field(
        default=None,
        description="Canonical tariff lookup key e.g. DELUXE_ROOM, CBC, USG_ABDOMEN, PULSE_OXIMETER",
    )
    billing_date: Optional[str] = None
    quantity: float = 1.0
    unit_rate: float = 0.0
    total_amount: float = 0.0
    source_page: int = 1
    box_2d: list[int] = Field(default_factory=lambda: [0, 0, 1000, 1000])


class ExtractedClaimPacket(BaseModel):
    patient_name: str
    patient_age: int
    patient_gender: str
    uhid: Optional[str] = None
    hospital_name: str
    hospital_id: str = "APOLLO_METRO_01"
    policy_id: str = "POL_GOLD_5L"
    admission_date: date
    discharge_date: date
    length_of_stay_days: int = Field(ge=1)
    ward_days: int = Field(ge=0)
    icu_days: int = Field(ge=0, default=0)
    room_category_occupied: str
    actual_daily_room_rent: float = 0.0
    actual_daily_icu_rent: float = 0.0
    is_accidental_emergency: bool = False
    preauth_approved_reserve: Optional[float] = None
    symptom_onset_notes: Optional[str] = None
    past_medical_history_notes: Optional[str] = None
    ped_evidence: Optional[EvidenceAnchor] = None
    diagnoses: list[DiagnosisEntry] = Field(default_factory=list)
    procedures_performed: list[str] = Field(default_factory=list)
    page_index: list[PageIndexEntry] = Field(default_factory=list)
    line_items: list[ExtractedLineItem] = Field(default_factory=list)
    extraction_latency_ms: int = 0


# --- Stage 3: Batch IRDAI & Billing-Head Classification ---

class ClassifiedLineItem(ExtractedLineItem):
    bucket: LineItemBucket
    confidence: float = Field(ge=0.0, le=1.0, default=0.95)
    needs_human_review: bool = False
    irdai_matched_term: Optional[str] = None


# --- Stage 4: Deterministic 7-Step Waterfall & Human Overrides ---

class OverrideAction(str, Enum):
    FORCE_PAYABLE = "force_payable"
    FORCE_NON_PAYABLE = "force_non_payable"


class OverrideState(BaseModel):
    consumables_rider_override: Optional[bool] = None
    room_limit_override: Optional[float] = None
    tariff_check_enabled: bool = True
    waive_waiting_period: bool = False
    line_overrides: dict[str, OverrideAction] = Field(default_factory=dict)
    bucket_overrides: dict[str, LineItemBucket] = Field(default_factory=dict)
    adjudicator_notes: str = ""


class LineDeductionBreakdown(BaseModel):
    step: int
    rule_code: str
    clause_citation: str
    explanation: str
    deducted_amount: float


class AdjudicatedLineItem(ClassifiedLineItem):
    gross_amount: float
    irdai_deduction: float = 0.0
    leakage_or_tariff_deduction: float = 0.0
    room_or_proportionate_deduction: float = 0.0
    admissible_before_caps: float
    deduction_reasons: list[LineDeductionBreakdown] = Field(default_factory=list)
    override_applied: Optional[str] = None


class EligibilityFinding(BaseModel):
    code: str
    severity: Literal["blocker", "warning", "pass"]
    clause_citation: str
    message: str


class WaterfallSummary(BaseModel):
    claim_stage: ClaimStage
    irdai_sla_minutes: int
    policy_id: str
    policy_name: str
    hospital_id: str
    hospital_name: str
    consumables_rider_active: bool
    eligible_daily_room_limit: float
    eligible_daily_icu_limit: float
    actual_daily_room_rent: float
    room_proportionate_ratio: float
    room_proportionate_deduction_pct: float
    gross_billed_amount: float
    preauth_approved_reserve: Optional[float] = None
    preauth_vs_final_delta: Optional[float] = None
    step1_irdai_non_payable_deduction: float
    step2_duplicate_unbundling_tariff_deduction: float
    step3_room_and_proportionate_deduction: float
    subtotal_after_line_deductions: float
    step4_disease_sublimit_deduction: float
    applied_sublimit_name: Optional[str] = None
    step5_voluntary_deductible: float
    step5_copay_pct: float
    step5_copay_deduction: float
    step6_sum_insured_cap_deduction: float
    available_sum_insured: float
    net_admissible_payable: float
    patient_out_of_pocket: float
    eligibility_blocked: bool = False
    eligibility_findings: list[EligibilityFinding] = Field(default_factory=list)
    adjudicated_items: list[AdjudicatedLineItem] = Field(default_factory=list)
    amber_review_count: int = 0
    calculation_ms: float = 0.0


# --- Stage 5: Gemini 4 Neon Deep Clinical Cross-Audit & Action Outputs ---

class ClinicalDiscrepancy(BaseModel):
    category: Literal["ped_waiting", "missing_proof", "bill_vs_clinical", "medical_necessity"]
    severity: Literal["critical", "warning", "info"]
    title: str
    detail: str
    clause_citation: str
    evidence: Optional[EvidenceAnchor] = None


class ClinicalAuditReport(BaseModel):
    recommended_disposition: Literal["APPROVE", "APPROVE_WITH_DEDUCTIONS", "QUERY_HOSPITAL", "ESCALATE_PED_REVIEW"]
    executive_clinical_summary: str
    discrepancies: list[ClinicalDiscrepancy] = Field(default_factory=list)
    missing_documents_checklist: list[str] = Field(default_factory=list)
    draft_approval_memo: str
    draft_hospital_query_letter: str
    patient_summary_english: str
    patient_summary_hindi: str
    interaction_id: Optional[str] = None
    audit_latency_ms: int = 0


# --- Customer Policy Shield: Option 1 (Policy Red-Flag X-Ray) & Option 2 (Cost Simulator) ---

class PolicyRedFlag(BaseModel):
    flag_id: str
    severity: Literal["critical", "watchout", "good"]
    title: str
    what_it_means_for_customer: str
    financial_impact_example: str
    clause_citation: str
    evidence: Optional[EvidenceAnchor] = None


class WaitingPeriodMilestone(BaseModel):
    milestone_name: str
    duration_months: int
    unlock_date: str
    is_cleared: bool
    covered_conditions: str


class PolicyXRayReport(BaseModel):
    audit_id: str
    policy_id: str
    policy_name: str
    insurer: str
    base_sum_insured: float
    policy_friendliness_score: float = Field(ge=0.0, le=100.0)
    decision_flags: dict[str, DecisionBinaryAnswer] = Field(default_factory=dict)
    extracted_policy_rules: dict
    red_flags: list[PolicyRedFlag] = Field(default_factory=list)
    waiting_period_timeline: list[WaitingPeriodMilestone] = Field(default_factory=list)
    summary_english: str
    summary_hindi: str
    latency_ms: int = 0


class SimulatorRequest(BaseModel):
    policy_id: str = "POL_GOLD_5L"
    hospital_id: str = "APOLLO_METRO_01"
    planned_procedure_name: str = "Laparoscopic Appendectomy"
    icd10_code: str = "K35.80"
    stay_days: int = Field(default=3, ge=1, le=60)
    estimated_total_bill: float = Field(default=150000.0, gt=0)
    chosen_daily_room_rent: float = Field(default=10000.0, gt=0)
    consumables_estimate_pct: float = Field(default=0.08, ge=0.0, le=0.40)
    pharmacy_implant_pct: float = Field(default=0.18, ge=0.0, le=0.70)


class SimulatedScenarioOutcome(BaseModel):
    scenario_label: str
    daily_room_rent: float
    gross_estimate: float
    insurer_payable: float
    customer_out_of_pocket: float
    room_and_proportionate_loss: float
    consumables_loss: float
    sublimit_or_copay_loss: float


class SimulatorResponse(BaseModel):
    policy_name: str
    eligible_daily_room_limit: float
    stay_within_cap: SimulatedScenarioOutcome
    chosen_room_scenario: SimulatedScenarioOutcome
    extra_penalty_from_room_upgrade: float
    recommendation_headline: str
    anti_query_document_checklist: list[str]
    preauth_timing_guidance: str


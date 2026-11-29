"""Async repositories for Policies, Policy X-Ray Audits, Hospital Tariffs, and Claims."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.config import IRDAI_SLA_MINUTES
from backend.db.models import (
    AuditLogModel,
    ClaimDocumentModel,
    ClaimLineItemModel,
    ClaimModel,
    HospitalTariffModel,
    PolicyAuditModel,
    PolicyModel,
    new_id,
)
from backend.schemas import (
    ClinicalAuditReport,
    ClassifiedLineItem,
    ExtractedClaimPacket,
    OverrideState,
    PacketTriageGate,
    PolicyXRayReport,
    WaterfallSummary,
)


class PolicyRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list_policies(self) -> list[dict]:
        rows = (await self.session.scalars(select(PolicyModel).order_by(PolicyModel.created_at))).all()
        return [
            {
                "policy_id": r.id,
                "source_type": r.source_type,
                "policy_name": r.policy_name,
                "insurer": r.insurer,
                "base_sum_insured": r.base_sum_insured,
                "available_sum_insured": r.available_sum_insured,
                "inception_date": r.inception_date,
                "rules": r.rules_payload,
            }
            for r in rows
        ]

    async def get_policy_rules(self, policy_id: str) -> Optional[dict]:
        row = await self.session.scalar(select(PolicyModel).where(PolicyModel.id == policy_id))
        return row.rules_payload if row else None

    async def list_hospitals(self) -> list[dict]:
        rows = (await self.session.scalars(select(HospitalTariffModel))).all()
        return [r.rules_payload for r in rows]

    async def get_hospital_rules(self, hospital_id: str) -> Optional[dict]:
        row = await self.session.scalar(
            select(HospitalTariffModel).where(HospitalTariffModel.id == hospital_id)
        )
        return row.rules_payload if row else None

    async def save_uploaded_policy_and_xray(
        self,
        report: PolicyXRayReport,
        pdf_filename: str,
        pdf_path: str,
    ) -> PolicyXRayReport:
        rules = report.extracted_policy_rules
        existing = await self.session.scalar(
            select(PolicyModel).where(PolicyModel.id == report.policy_id)
        )
        if not existing:
            self.session.add(
                PolicyModel(
                    id=report.policy_id,
                    source_type="customer_uploaded",
                    policy_name=report.policy_name,
                    insurer=report.insurer,
                    base_sum_insured=report.base_sum_insured,
                    available_sum_insured=float(
                        rules.get("available_sum_insured", report.base_sum_insured)
                    ),
                    inception_date=str(rules.get("policy_inception_date", "2025-01-01")),
                    rules_payload=rules,
                )
            )

        audit_row = PolicyAuditModel(
            id=report.audit_id,
            policy_id=report.policy_id,
            pdf_filename=pdf_filename,
            pdf_path=pdf_path,
            friendliness_score=report.policy_friendliness_score,
            decision_flags={k: v.model_dump() for k, v in report.decision_flags.items()},
            red_flags=[f.model_dump() for f in report.red_flags],
            waiting_period_timeline=[w.model_dump() for w in report.waiting_period_timeline],
            summary_english=report.summary_english,
            summary_hindi=report.summary_hindi,
        )
        self.session.add(audit_row)
        await self.session.commit()
        return report


class ClaimRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create_full_claim_record(
        self,
        claim_stage: str,
        policy_id: str,
        hospital_id: str,
        pdf_filename: str,
        pdf_path: str,
        triage: PacketTriageGate,
        extracted: ExtractedClaimPacket,
        classified_items: list[ClassifiedLineItem],
        waterfall: WaterfallSummary,
        clinical_audit: ClinicalAuditReport,
    ) -> str:
        claim_id = new_id("clm")
        sla_mins = IRDAI_SLA_MINUTES.get(claim_stage, 180)
        deadline = datetime.now(timezone.utc) + timedelta(minutes=sla_mins)

        status = (
            "queried"
            if clinical_audit.recommended_disposition == "QUERY_HOSPITAL"
            else "pending_review"
        )

        claim = ClaimModel(
            id=claim_id,
            policy_id=policy_id,
            hospital_id=hospital_id,
            patient_name=extracted.patient_name,
            current_stage=claim_stage,
            status=status,
            sla_deadline_at=deadline,
            preauth_reserve_amount=extracted.preauth_approved_reserve,
            gross_billed_amount=waterfall.gross_billed_amount,
            net_payable_amount=waterfall.net_admissible_payable,
            patient_out_of_pocket=waterfall.patient_out_of_pocket,
            neon_interaction_id=clinical_audit.interaction_id,
            triage_gate_json=triage.model_dump(mode="json"),
            extracted_packet_json=extracted.model_dump(mode="json"),
            classified_items_json=[i.model_dump(mode="json") for i in classified_items],
            waterfall_summary_json=waterfall.model_dump(mode="json"),
            clinical_audit_json=clinical_audit.model_dump(mode="json"),
            override_state_json=OverrideState().model_dump(mode="json"),
        )
        self.session.add(claim)

        self.session.add(
            ClaimDocumentModel(
                claim_id=claim_id,
                filename=pdf_filename,
                file_path=pdf_path,
                page_index_json=[p.model_dump(mode="json") for p in extracted.page_index],
            )
        )

        for adj in waterfall.adjudicated_items:
            self.session.add(
                ClaimLineItemModel(
                    claim_id=claim_id,
                    line_id=adj.line_id,
                    raw_description=adj.raw_description,
                    standardized_key=adj.standardized_key,
                    bucket=adj.bucket.value,
                    decision_confidence=adj.confidence,
                    billed_amount=adj.gross_amount,
                    admissible_amount=adj.admissible_before_caps,
                    source_page=adj.source_page,
                    box_2d=adj.box_2d,
                    deduction_breakdown=[d.model_dump(mode="json") for d in adj.deduction_reasons],
                )
            )

        self.session.add(
            AuditLogModel(
                claim_id=claim_id,
                actor="system_ai",
                action_type="initial_adjudication",
                payload_diff={
                    "stage": claim_stage,
                    "gross_billed": waterfall.gross_billed_amount,
                    "net_payable": waterfall.net_admissible_payable,
                    "disposition": clinical_audit.recommended_disposition,
                },
            )
        )

        await self.session.commit()
        return claim_id

    async def get_claim(self, claim_id: str) -> Optional[ClaimModel]:
        return await self.session.scalar(select(ClaimModel).where(ClaimModel.id == claim_id))

    async def get_latest_claim_document(self, claim_id: str) -> Optional[ClaimDocumentModel]:
        return await self.session.scalar(
            select(ClaimDocumentModel)
            .where(ClaimDocumentModel.claim_id == claim_id)
            .order_by(desc(ClaimDocumentModel.uploaded_at))
            .limit(1)
        )

    async def list_recent_claims(self, limit: int = 20) -> list[dict]:
        rows = (
            await self.session.scalars(
                select(ClaimModel).order_by(desc(ClaimModel.created_at)).limit(limit)
            )
        ).all()
        return [
            {
                "claim_id": r.id,
                "patient_name": r.patient_name,
                "policy_id": r.policy_id,
                "hospital_id": r.hospital_id,
                "current_stage": r.current_stage,
                "status": r.status,
                "gross_billed_amount": r.gross_billed_amount,
                "net_payable_amount": r.net_payable_amount,
                "patient_out_of_pocket": r.patient_out_of_pocket,
                "sla_deadline_at": r.sla_deadline_at.isoformat() if r.sla_deadline_at else None,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ]

    async def record_human_override_or_signoff(
        self,
        claim_id: str,
        action_type: str,
        override_state: OverrideState,
        updated_waterfall: WaterfallSummary,
        new_status: Optional[str] = None,
    ) -> None:
        claim = await self.get_claim(claim_id)
        if not claim:
            return
        prev_payable = claim.net_payable_amount
        claim.override_state_json = override_state.model_dump(mode="json")
        claim.waterfall_summary_json = updated_waterfall.model_dump(mode="json")
        claim.net_payable_amount = updated_waterfall.net_admissible_payable
        claim.patient_out_of_pocket = updated_waterfall.patient_out_of_pocket
        if new_status:
            claim.status = new_status

        self.session.add(
            AuditLogModel(
                claim_id=claim_id,
                actor="human_adjudicator",
                action_type=action_type,
                payload_diff={
                    "previous_net_payable": prev_payable,
                    "new_net_payable": updated_waterfall.net_admissible_payable,
                    "overrides": override_state.model_dump(mode="json"),
                    "status": claim.status,
                },
            )
        )
        await self.session.commit()

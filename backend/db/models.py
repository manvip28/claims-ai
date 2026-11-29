"""Async SQLAlchemy 2.0 ORM models for scalable multi-stage claims, policies,
customer policy X-ray audits, hospital tariffs, and immutable IRDAI audit logs.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional
from uuid import uuid4

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


class Base(DeclarativeBase):
    pass


class PolicyModel(Base):
    __tablename__ = "policies"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    source_type: Mapped[str] = mapped_column(String(32), default="seeded", index=True)
    policy_name: Mapped[str] = mapped_column(String(255))
    insurer: Mapped[str] = mapped_column(String(255))
    base_sum_insured: Mapped[float] = mapped_column(Float)
    available_sum_insured: Mapped[float] = mapped_column(Float)
    inception_date: Mapped[str] = mapped_column(String(32))
    rules_payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    claims: Mapped[list["ClaimModel"]] = relationship(back_populates="policy")
    audits: Mapped[list["PolicyAuditModel"]] = relationship(back_populates="policy")


class PolicyAuditModel(Base):
    __tablename__ = "policy_audits"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("polxray"))
    policy_id: Mapped[str] = mapped_column(ForeignKey("policies.id"), index=True)
    pdf_filename: Mapped[str] = mapped_column(String(255))
    pdf_path: Mapped[str] = mapped_column(String(512))
    friendliness_score: Mapped[float] = mapped_column(Float, default=70.0)
    decision_flags: Mapped[dict] = mapped_column(JSON, default=dict)
    red_flags: Mapped[list] = mapped_column(JSON, default=list)
    waiting_period_timeline: Mapped[list] = mapped_column(JSON, default=list)
    summary_english: Mapped[str] = mapped_column(Text, default="")
    summary_hindi: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    policy: Mapped["PolicyModel"] = relationship(back_populates="audits")


class HospitalTariffModel(Base):
    __tablename__ = "hospital_tariffs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    hospital_name: Mapped[str] = mapped_column(String(255))
    network_tier: Mapped[str] = mapped_column(String(128))
    rules_payload: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ClaimModel(Base):
    __tablename__ = "claims"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("clm"))
    policy_id: Mapped[str] = mapped_column(ForeignKey("policies.id"), index=True)
    hospital_id: Mapped[str] = mapped_column(String(64), index=True)
    patient_name: Mapped[str] = mapped_column(String(255), default="Unknown")
    current_stage: Mapped[str] = mapped_column(String(32), default="final_discharge", index=True)
    status: Mapped[str] = mapped_column(String(32), default="pending_review", index=True)
    sla_deadline_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    preauth_reserve_amount: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gross_billed_amount: Mapped[float] = mapped_column(Float, default=0.0)
    net_payable_amount: Mapped[float] = mapped_column(Float, default=0.0)
    patient_out_of_pocket: Mapped[float] = mapped_column(Float, default=0.0)
    neon_interaction_id: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)

    triage_gate_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    extracted_packet_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    classified_items_json: Mapped[Optional[list]] = mapped_column(JSON, nullable=True)
    waterfall_summary_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    clinical_audit_json: Mapped[Optional[dict]] = mapped_column(JSON, nullable=True)
    override_state_json: Mapped[dict] = mapped_column(JSON, default=dict)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    policy: Mapped["PolicyModel"] = relationship(back_populates="claims")
    documents: Mapped[list["ClaimDocumentModel"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    line_items: Mapped[list["ClaimLineItemModel"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )
    audit_logs: Mapped[list["AuditLogModel"]] = relationship(
        back_populates="claim", cascade="all, delete-orphan"
    )


class ClaimDocumentModel(Base):
    __tablename__ = "claim_documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("doc"))
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    filename: Mapped[str] = mapped_column(String(255))
    file_path: Mapped[str] = mapped_column(String(512))
    page_index_json: Mapped[list] = mapped_column(JSON, default=list)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    claim: Mapped["ClaimModel"] = relationship(back_populates="documents")


class ClaimLineItemModel(Base):
    __tablename__ = "claim_line_items"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("item"))
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    line_id: Mapped[str] = mapped_column(String(32))
    raw_description: Mapped[str] = mapped_column(String(512))
    standardized_key: Mapped[Optional[str]] = mapped_column(String(128), nullable=True)
    bucket: Mapped[str] = mapped_column(String(64))
    decision_confidence: Mapped[float] = mapped_column(Float, default=0.95)
    billed_amount: Mapped[float] = mapped_column(Float, default=0.0)
    admissible_amount: Mapped[float] = mapped_column(Float, default=0.0)
    source_page: Mapped[int] = mapped_column(Integer, default=1)
    box_2d: Mapped[list] = mapped_column(JSON, default=list)
    deduction_breakdown: Mapped[list] = mapped_column(JSON, default=list)

    claim: Mapped["ClaimModel"] = relationship(back_populates="line_items")


class AuditLogModel(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: new_id("aud"))
    claim_id: Mapped[str] = mapped_column(ForeignKey("claims.id"), index=True)
    actor: Mapped[str] = mapped_column(String(64))
    action_type: Mapped[str] = mapped_column(String(64))
    payload_diff: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    claim: Mapped["ClaimModel"] = relationship(back_populates="audit_logs")

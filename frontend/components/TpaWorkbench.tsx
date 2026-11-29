"use client";

import React, { useEffect, useMemo, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  Crosshair,
  Download,
  FileCheck2,
  History,
  MessageSquare,
  Play,
  Send,
  Upload,
  Volume2,
} from "lucide-react";
import PdfEvidenceViewer from "./PdfEvidenceViewer";
import { recalculateWaterfallClientSide } from "@/lib/adjudicator";
import {
  ClaimStage,
  ClassifiedLineItem,
  ClinicalAuditReport,
  ExtractedClaimPacket,
  OverrideAction,
  OverrideState,
  PacketTriageGate,
  WaterfallSummary,
} from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

function formatINR(val: number): string {
  return `₹${Math.round(val).toLocaleString("en-IN")}`;
}

const BUCKET_LABELS: Record<string, { label: string; style: string }> = {
  irdai_list_1_optional: {
    label: "IRDAI List I (Optional)",
    style: "border-ochre-border bg-ochre-bg text-ochre-text",
  },
  irdai_list_2_room_subsumed: {
    label: "IRDAI List II (Room)",
    style: "border-rose-border bg-rose-bg text-rose-text",
  },
  irdai_list_3_procedure_subsumed: {
    label: "IRDAI List III (Proc)",
    style: "border-rose-border bg-rose-bg text-rose-text",
  },
  irdai_list_4_treatment_subsumed: {
    label: "IRDAI List IV (Admin)",
    style: "border-rose-border bg-rose-bg text-rose-text",
  },
  payable_room_rent: {
    label: "Room Rent",
    style: "border-sky-border bg-sky-bg text-sky-text",
  },
  payable_icu_rent: {
    label: "ICU Rent",
    style: "border-sky-border bg-sky-bg text-sky-text",
  },
  payable_associated_medical: {
    label: "Associated Medical",
    style: "border-teal-border bg-teal-bg text-teal-accent",
  },
  payable_pharmacy_implant: {
    label: "Pharmacy / Implant (Exempt)",
    style: "border-sage-border bg-sage-bg text-sage-text",
  },
  other: {
    label: "Needs Review",
    style: "border-ochre-border bg-ochre-bg text-ochre-text",
  },
};

export default function TpaWorkbench() {
  const [samples, setSamples] = useState<any[]>([]);
  const [policies, setPolicies] = useState<any[]>([]);
  const [hospitals, setHospitals] = useState<any[]>([]);
  const [recentClaims, setRecentClaims] = useState<any[]>([]);
  const [ttsBusyLang, setTtsBusyLang] = useState<"en" | "hi" | null>(null);
  const [ttsError, setTtsError] = useState<string | null>(null);

  const [claimStage, setClaimStage] = useState<ClaimStage>("final_discharge");
  const [selectedPolicyId, setSelectedPolicyId] = useState("POL_GOLD_5L");
  const [selectedHospitalId, setSelectedHospitalId] = useState("APOLLO_METRO_01");

  // Streaming pipeline state
  const [isRunning, setIsRunning] = useState(false);
  const [pipelineError, setPipelineError] = useState<string | null>(null);
  const [activeStageLabel, setActiveStageLabel] = useState<string>("");

  const [claimId, setClaimId] = useState<string | null>(null);
  const [claimStatus, setClaimStatus] = useState<string>("pending_review");
  const [pdfUrl, setPdfUrl] = useState<string | null>(null);
  const [pdfFilename, setPdfFilename] = useState<string>("");

  const [triageGate, setTriageGate] = useState<PacketTriageGate | null>(null);
  const [extractedPacket, setExtractedPacket] = useState<ExtractedClaimPacket | null>(null);
  const [classifiedItems, setClassifiedItems] = useState<ClassifiedLineItem[]>([]);
  const [baseWaterfall, setBaseWaterfall] = useState<WaterfallSummary | null>(null);
  const [policyRules, setPolicyRules] = useState<Record<string, any> | null>(null);
  const [hospitalRules, setHospitalRules] = useState<Record<string, any> | null>(null);
  const [irdaiMs, setIrdaiMs] = useState<number>(0);
  const [clinicalAudit, setClinicalAudit] = useState<ClinicalAuditReport | null>(null);

  // Human-in-the-loop 0ms Override State
  const [overrides, setOverrides] = useState<OverrideState>({
    consumables_rider_override: null,
    room_limit_override: null,
    tariff_check_enabled: true,
    waive_waiting_period: false,
    line_overrides: {},
    bucket_overrides: {},
    adjudicator_notes: "",
  });

  // UI View State
  const [rightTab, setRightTab] = useState<"waterfall" | "clinical" | "outputs" | "copilot">(
    "waterfall"
  );
  const [activeHighlight, setActiveHighlight] = useState<{
    pageNumber: number;
    box2d?: number[];
    label?: string;
  } | null>(null);
  const [editableQueryLetter, setEditableQueryLetter] = useState<string>("");

  // Stateful Copilot State
  const [copilotInput, setCopilotInput] = useState("");
  const [copilotBusy, setCopilotBusy] = useState(false);
  const [interactionId, setInteractionId] = useState<string | null>(null);
  const [chatHistory, setChatHistory] = useState<{ role: "user" | "assistant"; text: string }[]>(
    []
  );

  const refreshCatalogAndHistory = async () => {
    try {
      const [sRes, cRes, hRes] = await Promise.all([
        fetch(`${API_BASE}/api/claims/samples`),
        fetch(`${API_BASE}/api/customer/catalog`),
        fetch(`${API_BASE}/api/claims`),
      ]);
      if (sRes.ok) {
        const sData = await sRes.json();
        setSamples(sData.samples || []);
      }
      if (cRes.ok) {
        const cData = await cRes.json();
        setPolicies(cData.policies || []);
        setHospitals(cData.hospitals || []);
      }
      if (hRes.ok) {
        const hData = await hRes.json();
        setRecentClaims(hData.claims || []);
      }
    } catch {
      // backend not booted yet
    }
  };

  useEffect(() => {
    refreshCatalogAndHistory();
  }, []);

  const loadSavedClaim = async (savedClaimId: string) => {
    if (!savedClaimId) return;
    setPipelineError(null);
    try {
      const res = await fetch(`${API_BASE}/api/claims/${savedClaimId}`);
      if (!res.ok) throw new Error("Failed to load saved claim");
      const data = await res.json();
      setClaimId(data.claim_id);
      setClaimStatus(data.status || "pending_review");
      setClaimStage(data.current_stage || "final_discharge");
      setSelectedPolicyId(data.policy_id || "POL_GOLD_5L");
      setSelectedHospitalId(data.hospital_id || "APOLLO_METRO_01");
      setPdfUrl(data.pdf_url ? `${API_BASE}${data.pdf_url}` : null);
      setPdfFilename(data.pdf_filename || "");
      setTriageGate(data.triage_gate || null);
      setExtractedPacket(data.extracted_packet || null);
      setClassifiedItems(data.classified_items || []);
      setBaseWaterfall(data.waterfall || null);
      setPolicyRules(data.policy_rules || null);
      setHospitalRules(data.hospital_rules || null);
      setClinicalAudit(data.clinical_audit || null);
      setEditableQueryLetter(data.clinical_audit?.draft_hospital_query_letter || "");
      setInteractionId(data.neon_interaction_id || data.clinical_audit?.interaction_id || null);
      setChatHistory([]);
      setOverrides({
        consumables_rider_override: data.override_state?.consumables_rider_override ?? null,
        room_limit_override: data.override_state?.room_limit_override ?? null,
        tariff_check_enabled: data.override_state?.tariff_check_enabled ?? true,
        waive_waiting_period: data.override_state?.waive_waiting_period ?? false,
        line_overrides: data.override_state?.line_overrides || {},
        bucket_overrides: data.override_state?.bucket_overrides || {},
        adjudicator_notes: data.override_state?.adjudicator_notes || "",
      });
    } catch (err: any) {
      setPipelineError(err.message || "Could not load claim record");
    }
  };

  const playPatientAudio = async (language: "en" | "hi") => {
    if (!claimId) return;
    setTtsBusyLang(language);
    setTtsError(null);
    try {
      const res = await fetch(`${API_BASE}/api/claims/${claimId}/tts`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ language }),
      });
      if (!res.ok) {
        const err = await res.json().catch(() => ({ detail: "TTS playback failed" }));
        throw new Error(err.detail || "TTS playback failed");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const audio = new Audio(url);
      audio.onended = () => URL.revokeObjectURL(url);
      await audio.play();
    } catch {
      // Graceful browser speech fallback if preview TTS model is quota-limited
      const text =
        language === "hi"
          ? clinicalAudit?.patient_summary_hindi
          : clinicalAudit?.patient_summary_english;
      if (text && typeof window !== "undefined" && "speechSynthesis" in window) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(text);
        utter.lang = language === "hi" ? "hi-IN" : "en-IN";
        window.speechSynthesis.speak(utter);
      } else {
        setTtsError("Unable to play patient audio");
      }
    } finally {
      setTtsBusyLang(null);
    }
  };

  // 0ms Instant Client-Side Waterfall Recalculation
  const liveWaterfall: WaterfallSummary | null = useMemo(() => {
    if (!baseWaterfall || !extractedPacket || !policyRules || !hospitalRules) {
      return baseWaterfall;
    }
    return recalculateWaterfallClientSide(
      baseWaterfall,
      extractedPacket,
      classifiedItems,
      policyRules,
      hospitalRules,
      overrides
    );
  }, [baseWaterfall, extractedPacket, classifiedItems, policyRules, hospitalRules, overrides]);

  const startAdjudicationStream = async (opts: {
    sampleId?: string;
    file?: File;
    stageOverride?: ClaimStage;
    policyOverride?: string;
    hospitalOverride?: string;
  }) => {
    const stageToUse = opts.stageOverride || claimStage;
    const polToUse = opts.policyOverride || selectedPolicyId;
    const hospToUse = opts.hospitalOverride || selectedHospitalId;

    setIsRunning(true);
    setPipelineError(null);
    setActiveStageLabel("Stage 1: Gemini Decision 1 Multimodal Triage Gate...");
    setTriageGate(null);
    setExtractedPacket(null);
    setClassifiedItems([]);
    setBaseWaterfall(null);
    setClinicalAudit(null);
    setClaimId(null);
    setClaimStatus("pending_review");
    setChatHistory([]);
    setOverrides({
      consumables_rider_override: null,
      room_limit_override: null,
      tariff_check_enabled: true,
      waive_waiting_period: false,
      line_overrides: {},
      bucket_overrides: {},
      adjudicator_notes: "",
    });

    try {
      const fd = new FormData();
      fd.append("claim_stage", stageToUse);
      fd.append("policy_id", polToUse);
      fd.append("hospital_id", hospToUse);
      if (opts.sampleId) fd.append("sample_id", opts.sampleId);
      if (opts.file) fd.append("file", opts.file);

      const response = await fetch(`${API_BASE}/api/claims/adjudicate/stream`, {
        method: "POST",
        body: fd,
      });

      if (!response.ok || !response.body) {
        const errBody = await response.text();
        throw new Error(errBody || `HTTP ${response.status}`);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const frames = buffer.split("\n\n");
        buffer = frames.pop() || "";

        for (const frame of frames) {
          const lines = frame.split("\n");
          let evName = "message";
          let dataStr = "";
          for (const ln of lines) {
            if (ln.startsWith("event:")) evName = ln.slice(6).trim();
            if (ln.startsWith("data:")) dataStr += ln.slice(5).trim();
          }
          if (!dataStr) continue;
          const payload = JSON.parse(dataStr);

          if (evName === "stage1_triage") {
            setTriageGate(payload.triage_gate);
            setPdfUrl(`${API_BASE}${payload.pdf_url}`);
            setPdfFilename(payload.pdf_filename);
            setActiveStageLabel(
              "Stage 2: Gemini 4 Hydrogen Native Multimodal Extraction (ICD-10 + BBoxes)..."
            );
          } else if (evName === "stage2_extracted") {
            setExtractedPacket(payload.extracted_packet);
            setActiveStageLabel(
              "Stage 3 & 4: Gemini Decision 1 Batch IRDAI + 7-Step Deterministic Waterfall..."
            );
          } else if (evName === "stage3_4_waterfall") {
            setIrdaiMs(payload.irdai_classification_ms || 0);
            setClassifiedItems(payload.classified_items || []);
            setBaseWaterfall(payload.waterfall);
            setPolicyRules(payload.policy_rules);
            setHospitalRules(payload.hospital_rules);
            setActiveStageLabel(
              "Stage 5: Gemini 4 Neon Deep Clinical-Financial Cross-Audit..."
            );
          } else if (evName === "stage5_complete") {
            setClaimId(payload.claim_id);
            setClinicalAudit(payload.clinical_audit);
            setEditableQueryLetter(payload.clinical_audit?.draft_hospital_query_letter || "");
            setInteractionId(payload.clinical_audit?.interaction_id || null);
            setActiveStageLabel("");
            refreshCatalogAndHistory();
          } else if (evName === "pipeline_error") {
            throw new Error(payload.detail || "Pipeline execution error");
          }
        }
      }
    } catch (err: any) {
      setPipelineError(err.message || "Adjudication stream failed");
      setActiveStageLabel("");
    } finally {
      setIsRunning(false);
    }
  };

  const persistSignOffOrOverrides = async (signOff?: "approved" | "queried") => {
    if (!claimId) return;
    const res = await fetch(`${API_BASE}/api/claims/${claimId}/override`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        override_state: overrides,
        sign_off_action: signOff || null,
      }),
    });
    if (res.ok) {
      const data = await res.json();
      setClaimStatus(data.status);
      refreshCatalogAndHistory();
    }
  };

  const sendCopilotMessage = async (presetPrompt?: string) => {
    const q = (presetPrompt || copilotInput).trim();
    if (!q || !claimId) return;
    if (!presetPrompt) setCopilotInput("");
    setChatHistory((prev) => [...prev, { role: "user", text: q }]);
    setCopilotBusy(true);
    try {
      const res = await fetch(`${API_BASE}/api/claims/${claimId}/copilot`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question: q,
          previous_interaction_id: interactionId,
        }),
      });
      const data = await res.json();
      if (res.ok) {
        setInteractionId(data.interaction_id);
        setChatHistory((prev) => [...prev, { role: "assistant", text: data.answer }]);
      }
    } finally {
      setCopilotBusy(false);
    }
  };

  const sortedItems = useMemo(() => {
    if (!liveWaterfall) return [];
    return [...liveWaterfall.adjudicated_items].sort((a, b) => {
      if (a.needs_human_review !== b.needs_human_review) {
        return a.needs_human_review ? -1 : 1;
      }
      return 0;
    });
  }, [liveWaterfall]);

  const slaMins = claimStage === "final_discharge" ? 180 : 60;

  return (
    <div className="mx-auto max-w-[1480px] px-5 py-4">
      {/* Control & Sample Packet Launcher Strip */}
      <div className="mb-4 rounded-md border border-borderSubtle bg-surface p-3.5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2.5">
            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wider text-ink-faint">
                TPA Claim Lifecycle Stage
              </label>
              <select
                value={claimStage}
                onChange={(e) => setClaimStage(e.target.value as ClaimStage)}
                className="mt-0.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink"
              >
                <option value="pre_auth">Stage A: Cashless Pre-Auth (60m SLA)</option>
                <option value="enhancement">Stage B: Interim Enhancement (60m SLA)</option>
                <option value="query_loop">Stage C: Query Re-Assessment (60m SLA)</option>
                <option value="final_discharge">Stage D: Final Discharge Settlement (180m SLA)</option>
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wider text-ink-faint">
                Policy Schedule
              </label>
              <select
                value={selectedPolicyId}
                onChange={(e) => setSelectedPolicyId(e.target.value)}
                className="mt-0.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink"
              >
                {policies.length > 0 ? (
                  policies.map((p) => (
                    <option key={p.policy_id} value={p.policy_id}>
                      {p.policy_name}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="POL_GOLD_5L">Suraksha Health Gold — ₹5L (1% Room Cap)</option>
                    <option value="POL_CARE_5L_FLEX">Arogya Flexi Shield — ₹5L (Rider ON)</option>
                    <option value="POL_SENIOR_5L">Varishta Senior Care — ₹5L (20% Co-Pay)</option>
                  </>
                )}
              </select>
            </div>

            <div>
              <label className="block text-[10px] font-semibold uppercase tracking-wider text-ink-faint">
                Network Hospital Tariff
              </label>
              <select
                value={selectedHospitalId}
                onChange={(e) => setSelectedHospitalId(e.target.value)}
                className="mt-0.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1.5 text-xs font-medium text-ink"
              >
                {hospitals.length > 0 ? (
                  hospitals.map((h) => (
                    <option key={h.hospital_id} value={h.hospital_id}>
                      {h.hospital_name}
                    </option>
                  ))
                ) : (
                  <>
                    <option value="APOLLO_METRO_01">Lifeline Metro Hospital (SOC Tariff)</option>
                    <option value="FORTIS_PPN_02">Sunrise Care Hospital (GIPSA PPN)</option>
                  </>
                )}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {recentClaims.length > 0 && (
              <div className="flex items-center gap-1.5 rounded border border-borderSubtle bg-canvas px-2 py-1">
                <History className="h-3.5 w-3.5 text-ink-muted" />
                <select
                  value={claimId || ""}
                  onChange={(e) => loadSavedClaim(e.target.value)}
                  className="max-w-[200px] bg-transparent text-xs font-medium text-ink focus:outline-none"
                  title="Reload a previously adjudicated claim from database"
                >
                  <option value="">Recent Claims ({recentClaims.length})</option>
                  {recentClaims.map((c) => (
                    <option key={c.claim_id} value={c.claim_id}>
                      {c.patient_name} • {formatINR(c.net_payable_amount)} ({c.status})
                    </option>
                  ))}
                </select>
              </div>
            )}

            <span className="flex items-center gap-1.5 rounded border border-sage-border bg-sage-bg px-2.5 py-1.5 text-xs font-semibold tabular-nums text-sage-text">
              <Clock className="h-3.5 w-3.5" />
              IRDAI 2024 Mandate: {slaMins}m SLA Active
            </span>

            <label className="flex cursor-pointer items-center gap-1.5 rounded border border-teal-accent bg-teal-accent px-3 py-1.5 text-xs font-semibold text-white hover:bg-teal-hover">
              <Upload className="h-3.5 w-3.5" />
              Upload Hospital PDF Packet
              <input
                type="file"
                accept="application/pdf"
                className="hidden"
                disabled={isRunning}
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) startAdjudicationStream({ file: f });
                }}
              />
            </label>
          </div>
        </div>

        {/* 1-Click Synthetic Multi-Document Hospital Demo Cases */}
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-borderSubtle pt-3">
          <span className="text-[11px] font-semibold text-ink-muted">Live Demo Packets:</span>
          {samples.length === 0 ? (
            <span className="text-xs text-ink-faint">
              Connecting to backend API ({API_BASE}) for sample packets...
            </span>
          ) : (
            samples.map((s) => (
              <button
                key={s.sample_id}
                type="button"
                disabled={isRunning}
                onClick={() => {
                  setClaimStage(s.recommended_stage);
                  setSelectedPolicyId(s.policy_id);
                  setSelectedHospitalId(s.hospital_id);
                  startAdjudicationStream({
                    sampleId: s.sample_id,
                    stageOverride: s.recommended_stage,
                    policyOverride: s.policy_id,
                    hospitalOverride: s.hospital_id,
                  });
                }}
                className="flex items-center gap-1.5 rounded border border-borderSubtle bg-canvas px-2.5 py-1 text-xs font-medium text-ink hover:border-teal-border hover:bg-teal-bg hover:text-teal-accent disabled:opacity-50"
              >
                <Play className="h-3 w-3 text-teal-accent" />
                {s.title}
              </button>
            ))
          )}
        </div>

        {/* Live Progressive SSE Pipeline Telemetry Strip */}
        {(isRunning || triageGate) && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-borderSubtle pt-2.5 text-[11px] tabular-nums">
            <span
              className={`rounded border px-2 py-0.5 font-medium ${
                triageGate
                  ? "border-sage-border bg-sage-bg text-sage-text"
                  : "border-ochre-border bg-ochre-bg text-ochre-text"
              }`}
            >
              1. Decision 1 Gate: {triageGate ? `${triageGate.latency_ms}ms` : "running..."}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-medium ${
                extractedPacket
                  ? "border-sage-border bg-sage-bg text-sage-text"
                  : "border-borderSubtle bg-canvas text-ink-faint"
              }`}
            >
              2. Hydrogen Multimodal OCR:{" "}
              {extractedPacket
                ? `${(extractedPacket.extraction_latency_ms / 1000).toFixed(1)}s`
                : "pending"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-medium ${
                liveWaterfall
                  ? "border-sage-border bg-sage-bg text-sage-text"
                  : "border-borderSubtle bg-canvas text-ink-faint"
              }`}
            >
              3. Decision 1 IRDAI Batch: {liveWaterfall ? `${irdaiMs}ms` : "pending"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-medium ${
                liveWaterfall
                  ? "border-teal-border bg-teal-bg text-teal-accent"
                  : "border-borderSubtle bg-canvas text-ink-faint"
              }`}
            >
              4. Math Waterfall: {liveWaterfall ? `${liveWaterfall.calculation_ms}ms` : "pending"}
            </span>
            <span
              className={`rounded border px-2 py-0.5 font-medium ${
                clinicalAudit
                  ? "border-sage-border bg-sage-bg text-sage-text"
                  : "border-borderSubtle bg-canvas text-ink-faint"
              }`}
            >
              5. Neon Cross-Audit:{" "}
              {clinicalAudit
                ? `${(clinicalAudit.audit_latency_ms / 1000).toFixed(1)}s`
                : isRunning
                ? "reasoning..."
                : "pending"}
            </span>

            {activeStageLabel && (
              <span className="ml-auto font-medium text-teal-accent">{activeStageLabel}</span>
            )}
          </div>
        )}

        {pipelineError && (
          <div className="mt-2.5 rounded border border-rose-border bg-rose-bg px-3 py-2 text-xs text-rose-text">
            {pipelineError}
          </div>
        )}
      </div>

      {/* Main Split-Screen Adjudicator Workbench */}
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Pane: Multi-Doc PDF Viewer with Bounding-Box Highlights */}
        <div className="h-[780px] lg:col-span-5">
          <PdfEvidenceViewer
            pdfUrl={pdfUrl}
            filename={pdfFilename}
            pageIndex={extractedPacket?.page_index || []}
            activeHighlight={activeHighlight}
          />
        </div>

        {/* Right Pane: Adjudication Breakdown, Clinical Audit, Outputs & Copilot */}
        <div className="flex h-[780px] flex-col rounded-md border border-borderSubtle bg-surface lg:col-span-7">
          {/* Right Pane Navigation Tabs */}
          <div className="flex flex-wrap items-center justify-between border-b border-borderSubtle bg-canvas px-3 py-2">
            <div className="flex items-center gap-1.5">
              {[
                { id: "waterfall", label: "1. Waterfall & Bill Audit" },
                { id: "clinical", label: "2. Clinical & PED Audit" },
                { id: "outputs", label: "3. Sign-Off, Query & Patient Card" },
                { id: "copilot", label: "4. Adjudicator Copilot" },
              ].map((t) => (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => setRightTab(t.id as any)}
                  className={`rounded border px-2.5 py-1 text-xs font-semibold transition-colors ${
                    rightTab === t.id
                      ? "border-teal-accent bg-teal-accent text-white"
                      : "border-borderSubtle bg-surface text-ink-muted hover:text-ink"
                  }`}
                >
                  {t.label}
                </button>
              ))}
            </div>

            {claimStatus === "approved" && (
              <span className="rounded border border-sage-border bg-sage-bg px-2.5 py-0.5 text-xs font-bold text-sage-text">
                SIGNED OFF &amp; APPROVED
              </span>
            )}
          </div>

          {/* Right Pane Body */}
          <div className="flex-1 overflow-y-auto p-4">
            {!liveWaterfall && !triageGate ? (
              <div className="flex h-full flex-col items-center justify-center text-center">
                <FileCheck2 className="mb-3 h-9 w-9 text-teal-accent" />
                <p className="text-sm font-semibold text-ink">
                  Ready for Cashless Pre-Auth &amp; Discharge Triage
                </p>
                <p className="mt-1 max-w-md text-xs text-ink-muted">
                  Click any live demo hospital packet above or upload a multi-page hospital PDF to run Gemini Decision 1 + Hydrogen + Deterministic Waterfall + Neon Cross-Audit.
                </p>
              </div>
            ) : (
              <>
                {rightTab === "waterfall" && liveWaterfall && (
                  <div className="space-y-4">
                    {/* Patient & Pre-Auth Delta Strip */}
                    {extractedPacket && (
                      <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-borderSubtle bg-canvas px-3 py-2 text-xs">
                        <div>
                          <span className="font-bold text-ink">{extractedPacket.patient_name}</span>{" "}
                          <span className="text-ink-muted">
                            ({extractedPacket.patient_age}/{extractedPacket.patient_gender}) •{" "}
                            {extractedPacket.diagnoses
                              .map((d) => `${d.description} [${d.icd10_code}]`)
                              .join(", ")}
                          </span>
                        </div>
                        {liveWaterfall.preauth_approved_reserve != null && (
                          <span className="rounded border border-sky-border bg-sky-bg px-2 py-0.5 text-[11px] font-medium tabular-nums text-sky-text">
                            Pre-Auth Reserve: {formatINR(liveWaterfall.preauth_approved_reserve)} | Final Delta: +
                            {formatINR(liveWaterfall.preauth_vs_final_delta || 0)}
                          </span>
                        )}
                      </div>
                    )}

                    {/* Eligibility Blocker Banner */}
                    {liveWaterfall.eligibility_blocked && (
                      <div className="flex items-center justify-between gap-3 rounded border border-rose-border bg-rose-bg p-3 text-xs text-rose-text">
                        <div>
                          <p className="font-bold">
                            Policy Waiting-Period Blocker Triggered (Net Payable Held at ₹0)
                          </p>
                          <p className="mt-0.5">
                            {liveWaterfall.eligibility_findings
                              .filter((f) => f.severity === "blocker")
                              .map((f) => f.message)
                              .join(" ")}
                          </p>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setOverrides((o) => ({
                              ...o,
                              waive_waiting_period: !o.waive_waiting_period,
                            }))
                          }
                          className="shrink-0 rounded border border-rose-text/30 bg-surface px-2.5 py-1 font-semibold text-rose-text"
                        >
                          Waive Waiting Period (Preview Sub-Limit Math)
                        </button>
                      </div>
                    )}

                    {/* 7-Step Financial KPI Strip */}
                    <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                      <div className="rounded border border-borderSubtle bg-canvas p-2.5">
                        <div className="text-[11px] text-ink-faint">Gross Hospital Bill</div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-ink">
                          {formatINR(liveWaterfall.gross_billed_amount)}
                        </div>
                      </div>
                      <div className="rounded border border-rose-border bg-rose-bg p-2.5">
                        <div className="text-[11px] text-rose-text">
                          IRDAI Non-Payables (Lists I–IV)
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-rose-text">
                          − {formatINR(liveWaterfall.step1_irdai_non_payable_deduction)}
                        </div>
                      </div>
                      <div className="rounded border border-ochre-border bg-ochre-bg p-2.5">
                        <div className="text-[11px] text-ochre-text">
                          Duplicate, Unbundling &amp; SOC Tariff
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-ochre-text">
                          − {formatINR(liveWaterfall.step2_duplicate_unbundling_tariff_deduction)}
                        </div>
                      </div>
                      <div className="rounded border border-rose-border bg-rose-bg p-2.5">
                        <div className="text-[11px] text-rose-text">
                          Room Cap &amp; {liveWaterfall.room_proportionate_deduction_pct}% Proportionate Cut
                        </div>
                        <div className="mt-0.5 text-sm font-bold tabular-nums text-rose-text">
                          − {formatINR(liveWaterfall.step3_room_and_proportionate_deduction)}
                        </div>
                      </div>
                      <div className="rounded border border-sage-border bg-sage-bg p-2.5">
                        <div className="text-[11px] font-semibold text-sage-text">
                          Net Admissible Payable
                        </div>
                        <div className="mt-0.5 text-base font-bold tabular-nums text-sage-text">
                          {formatINR(liveWaterfall.net_admissible_payable)}
                        </div>
                      </div>
                      <div className="rounded border border-borderSubtle bg-canvas p-2.5">
                        <div className="text-[11px] font-semibold text-ink-muted">
                          Patient Out-of-Pocket
                        </div>
                        <div className="mt-0.5 text-base font-bold tabular-nums text-ink">
                          {formatINR(liveWaterfall.patient_out_of_pocket)}
                        </div>
                      </div>
                    </div>

                    {(liveWaterfall.step4_disease_sublimit_deduction > 0 ||
                      liveWaterfall.step5_copay_deduction > 0) && (
                      <div className="flex flex-wrap gap-2 text-xs tabular-nums">
                        {liveWaterfall.step4_disease_sublimit_deduction > 0 && (
                          <span className="rounded border border-ochre-border bg-ochre-bg px-2.5 py-1 text-ochre-text">
                            Sub-Limit Cut ({liveWaterfall.applied_sublimit_name}): −{" "}
                            {formatINR(liveWaterfall.step4_disease_sublimit_deduction)}
                          </span>
                        )}
                        {liveWaterfall.step5_copay_deduction > 0 && (
                          <span className="rounded border border-sky-border bg-sky-bg px-2.5 py-1 text-sky-text">
                            Co-Pay ({liveWaterfall.step5_copay_pct}%): −{" "}
                            {formatINR(liveWaterfall.step5_copay_deduction)}
                          </span>
                        )}
                      </div>
                    )}

                    {/* 0ms Live Override Controls */}
                    <div className="flex flex-wrap items-center justify-between gap-2.5 rounded border border-teal-border bg-teal-bg/60 px-3 py-2 text-xs">
                      <span className="font-semibold text-teal-accent">
                        0ms Deterministic Overrides:
                      </span>
                      <div className="flex flex-wrap items-center gap-3">
                        <label className="flex cursor-pointer items-center gap-1.5 font-medium text-ink">
                          <input
                            type="checkbox"
                            checked={liveWaterfall.consumables_rider_active}
                            onChange={(e) =>
                              setOverrides((o) => ({
                                ...o,
                                consumables_rider_override: e.target.checked,
                              }))
                            }
                            className="accent-teal-accent"
                          />
                          Consumables Rider (List I)
                        </label>

                        <label className="flex cursor-pointer items-center gap-1.5 font-medium text-ink">
                          <input
                            type="checkbox"
                            checked={overrides.tariff_check_enabled}
                            onChange={(e) =>
                              setOverrides((o) => ({
                                ...o,
                                tariff_check_enabled: e.target.checked,
                              }))
                            }
                            className="accent-teal-accent"
                          />
                          Network SOC / Unbundling Check
                        </label>

                        <div className="flex items-center gap-1">
                          <span className="text-ink-muted">Room Cap ₹:</span>
                          <input
                            type="number"
                            step={1000}
                            value={
                              overrides.room_limit_override ??
                              liveWaterfall.eligible_daily_room_limit
                            }
                            onChange={(e) =>
                              setOverrides((o) => ({
                                ...o,
                                room_limit_override: Number(e.target.value),
                              }))
                            }
                            className="w-20 rounded border border-borderSubtle bg-surface px-1.5 py-0.5 text-xs tabular-nums"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Itemized Audit Table */}
                    <div className="overflow-x-auto rounded border border-borderSubtle">
                      <table className="w-full border-collapse text-left text-xs">
                        <thead className="border-b border-borderSubtle bg-canvas text-[11px] uppercase text-ink-muted">
                          <tr>
                            <th className="px-2.5 py-2">Item &amp; Clause Trace</th>
                            <th className="px-2 py-2">Bucket &amp; Conf</th>
                            <th className="px-2 py-2 text-right">Billed</th>
                            <th className="px-2 py-2 text-right">Deducted</th>
                            <th className="px-2 py-2 text-right">Payable</th>
                            <th className="px-2 py-2 text-center">Override</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-borderSubtle">
                          {sortedItems.map((row) => {
                            const totalCut = Number(
                              (
                                row.irdai_deduction +
                                row.leakage_or_tariff_deduction +
                                row.room_or_proportionate_deduction
                              ).toFixed(2)
                            );
                            const bMeta =
                              BUCKET_LABELS[row.bucket] || BUCKET_LABELS.other;
                            const isAmber =
                              row.needs_human_review && !overrides.line_overrides[row.line_id];

                            return (
                              <tr
                                key={row.line_id}
                                onClick={() =>
                                  setActiveHighlight({
                                    pageNumber: row.source_page,
                                    box2d: row.box_2d,
                                    label: `${row.line_id}: ${row.raw_description}`,
                                  })
                                }
                                className={`cursor-pointer transition-colors hover:bg-canvas ${
                                  isAmber ? "bg-ochre-bg/50" : "bg-surface"
                                }`}
                              >
                                <td className="px-2.5 py-2">
                                  <div className="flex items-center gap-1.5 font-semibold text-ink">
                                    <Crosshair className="h-3 w-3 shrink-0 text-teal-accent" />
                                    <span>
                                      [{row.line_id}] {row.raw_description}
                                    </span>
                                    <span className="text-[10px] font-normal text-ink-faint">
                                      (P{row.source_page})
                                    </span>
                                  </div>
                                  {row.deduction_reasons.map((dr, i) => (
                                    <div
                                      key={i}
                                      className="mt-0.5 text-[11px] text-rose-text"
                                    >
                                      • {dr.clause_citation}: {dr.explanation}
                                    </div>
                                  ))}
                                  {row.override_applied && (
                                    <div className="mt-0.5 text-[11px] font-medium text-teal-accent">
                                      • {row.override_applied}
                                    </div>
                                  )}
                                </td>
                                <td className="px-2 py-2">
                                  <span
                                    className={`inline-block rounded border px-1.5 py-0.5 text-[10px] font-semibold ${bMeta.style}`}
                                  >
                                    {bMeta.label}
                                  </span>
                                  <div className="mt-0.5 text-[10px] tabular-nums text-ink-faint">
                                    Conf: {Math.round(row.confidence * 100)}%
                                    {isAmber ? " • Review" : ""}
                                  </div>
                                </td>
                                <td className="px-2 py-2 text-right font-medium tabular-nums text-ink">
                                  {formatINR(row.gross_amount)}
                                </td>
                                <td className="px-2 py-2 text-right font-medium tabular-nums text-rose-text">
                                  {totalCut > 0 ? `−${formatINR(totalCut)}` : "₹0"}
                                </td>
                                <td className="px-2 py-2 text-right font-bold tabular-nums text-sage-text">
                                  {formatINR(row.admissible_before_caps)}
                                </td>
                                <td
                                  className="px-2 py-2 text-center"
                                  onClick={(e) => e.stopPropagation()}
                                >
                                  <select
                                    value={overrides.line_overrides[row.line_id] || ""}
                                    onChange={(e) => {
                                      const val = e.target.value as OverrideAction | "";
                                      setOverrides((prev) => {
                                        const nextMap = { ...prev.line_overrides };
                                        if (!val) delete nextMap[row.line_id];
                                        else nextMap[row.line_id] = val;
                                        return { ...prev, line_overrides: nextMap };
                                      });
                                    }}
                                    className="rounded border border-borderSubtle bg-canvas px-1.5 py-0.5 text-[11px] text-ink"
                                  >
                                    <option value="">Auto Rule</option>
                                    <option value="force_payable">Approve 100%</option>
                                    <option value="force_non_payable">Deduct 100%</option>
                                  </select>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}

                {rightTab === "clinical" && (
                  <div className="space-y-4">
                    {/* Stage 1 Decision 1 Gate Card */}
                    {triageGate && (
                      <div className="rounded border border-borderSubtle bg-canvas p-3.5">
                        <div className="mb-2 flex items-center justify-between">
                          <span className="text-xs font-bold text-ink">
                            Stage 1: Gemini Decision 1 Completeness &amp; PED Risk Gate
                          </span>
                          <span className="rounded border border-teal-border bg-teal-bg px-2 py-0.5 text-[11px] font-semibold text-teal-accent">
                            Route: {triageGate.triage_route} (
                            {Math.round(triageGate.triage_route_confidence * 100)}% conf)
                          </span>
                        </div>
                        <div className="grid grid-cols-2 gap-2 text-xs sm:grid-cols-3">
                          {[
                            ["Discharge / Pre-Auth Doc", triageGate.has_discharge_summary],
                            ["Itemized Bill", triageGate.has_itemized_bill],
                            ["Lab / Radiology Proof", triageGate.has_diagnostic_proof],
                            ["Implant MRP Sticker", triageGate.has_implant_invoice],
                            ["Doctor / ER Notes", triageGate.has_clinical_notes],
                          ].map(([lbl, obj]: any) => {
                            const ok = obj.probability_yes >= 0.5;
                            return (
                              <div
                                key={lbl}
                                className={`rounded border px-2.5 py-1.5 ${
                                  ok
                                    ? "border-sage-border bg-sage-bg text-sage-text"
                                    : "border-rose-border bg-rose-bg text-rose-text"
                                }`}
                              >
                                <div className="font-semibold">
                                  {lbl}: {ok ? "PRESENT" : "MISSING"}
                                </div>
                                <div className="text-[10px] tabular-nums opacity-85">
                                  P(yes)={Math.round(obj.probability_yes * 100)}% • Conf=
                                  {Math.round(obj.confidence * 100)}%
                                </div>
                              </div>
                            );
                          })}
                          <div className="rounded border border-ochre-border bg-ochre-bg px-2.5 py-1.5 text-ochre-text">
                            <div className="font-semibold">
                              PED / Wait Risk: {triageGate.ped_waiting_risk_score.toFixed(2)} / 2.0
                            </div>
                            <div className="text-[10px] tabular-nums">
                              Conf={Math.round(triageGate.ped_waiting_risk_confidence * 100)}%
                            </div>
                          </div>
                        </div>
                      </div>
                    )}

                    {/* Stage 5 Gemini 4 Neon Discrepancies */}
                    {clinicalAudit ? (
                      <>
                        <div className="rounded border border-borderSubtle bg-surface p-3.5">
                          <div className="flex items-center justify-between">
                            <span className="text-xs font-bold text-ink">
                              Gemini 4 Neon Executive Clinical Synthesis
                            </span>
                            <span className="rounded border border-sky-border bg-sky-bg px-2 py-0.5 text-[11px] font-semibold text-sky-text">
                              Recommended: {clinicalAudit.recommended_disposition}
                            </span>
                          </div>
                          <p className="mt-1.5 text-xs leading-relaxed text-ink-muted">
                            {clinicalAudit.executive_clinical_summary}
                          </p>
                        </div>

                        {clinicalAudit.missing_documents_checklist.length > 0 && (
                          <div className="rounded border border-rose-border bg-rose-bg p-3.5 text-xs text-rose-text">
                            <div className="font-bold">
                              Missing Mandatory Evidence (Triggers Hospital Query):
                            </div>
                            <ul className="mt-1.5 list-disc space-y-1 pl-4">
                              {clinicalAudit.missing_documents_checklist.map((m) => (
                                <li key={m}>{m}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        <div className="space-y-2.5">
                          {clinicalAudit.discrepancies.map((d, idx) => (
                            <div
                              key={idx}
                              onClick={() => {
                                if (d.evidence) {
                                  setActiveHighlight({
                                    pageNumber: d.evidence.page_number,
                                    box2d: d.evidence.box_2d,
                                    label: d.title,
                                  });
                                }
                              }}
                              className={`cursor-pointer rounded border p-3 text-xs ${
                                d.severity === "critical"
                                  ? "border-rose-border bg-rose-bg text-rose-text"
                                  : d.severity === "warning"
                                  ? "border-ochre-border bg-ochre-bg text-ochre-text"
                                  : "border-sky-border bg-sky-bg text-sky-text"
                              }`}
                            >
                              <div className="flex items-center justify-between font-bold">
                                <span>{d.title}</span>
                                <span className="text-[10px] uppercase">
                                  {d.clause_citation}
                                  {d.evidence ? ` • P${d.evidence.page_number}` : ""}
                                </span>
                              </div>
                              <p className="mt-1">{d.detail}</p>
                              {d.evidence?.quoted_text && (
                                <p className="mt-1 italic opacity-90">
                                  Quoted PDF Text: &ldquo;{d.evidence.quoted_text}&rdquo;
                                </p>
                              )}
                            </div>
                          ))}
                        </div>
                      </>
                    ) : (
                      <div className="flex items-center gap-2 rounded border border-borderSubtle bg-canvas p-4 text-xs text-ink-muted">
                        <AlertCircle className="h-4 w-4 text-teal-accent" />
                        Waiting for Stage 5 Gemini 4 Neon clinical cross-audit...
                      </div>
                    )}
                  </div>
                )}

                {rightTab === "outputs" && liveWaterfall && (
                  <div className="space-y-4">
                    {/* Explicit Human Sign-Off Bar */}
                    <div className="flex flex-wrap items-center justify-between gap-3 rounded border border-borderSubtle bg-canvas p-3.5">
                      <div>
                        <p className="text-xs font-bold text-ink">
                          Human-in-the-Loop Adjudicator Sign-Off Required
                        </p>
                        <p className="text-[11px] text-ink-muted">
                          Unresolved Amber items: {liveWaterfall.amber_review_count} • Final Net Payable:{" "}
                          <strong className="tabular-nums text-sage-text">
                            {formatINR(liveWaterfall.net_admissible_payable)}
                          </strong>
                        </p>
                      </div>
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => persistSignOffOrOverrides("queried")}
                          className="rounded border border-ochre-border bg-ochre-bg px-3 py-1.5 text-xs font-semibold text-ochre-text"
                        >
                          Issue Hospital Query
                        </button>
                        <button
                          type="button"
                          onClick={() => persistSignOffOrOverrides("approved")}
                          className="flex items-center gap-1.5 rounded border border-teal-accent bg-teal-accent px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-teal-hover"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Approve &amp; Sign Off Settlement
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            const blob = new Blob(
                              [
                                JSON.stringify(
                                  {
                                    claim_id: claimId,
                                    status: claimStatus,
                                    waterfall: liveWaterfall,
                                    clinical_audit: clinicalAudit,
                                    overrides,
                                  },
                                  null,
                                  2
                                ),
                              ],
                              { type: "application/json" }
                            );
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement("a");
                            a.href = url;
                            a.download = `${claimId || "claim"}_erp_settlement.json`;
                            a.click();
                          }}
                          className="flex items-center gap-1 rounded border border-borderSubtle bg-surface px-2.5 py-1.5 text-xs font-medium text-ink"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Export ERP JSON
                        </button>
                      </div>
                    </div>

                    {clinicalAudit && (
                      <>
                        <div>
                          <label className="block text-xs font-semibold text-ink">
                            Hospital Query Letter (Editable for Instant Dispatch)
                          </label>
                          <textarea
                            rows={6}
                            value={editableQueryLetter}
                            onChange={(e) => setEditableQueryLetter(e.target.value)}
                            className="mt-1 w-full rounded border border-borderSubtle bg-canvas p-2.5 font-mono text-xs text-ink"
                          />
                        </div>

                        <div>
                          <label className="block text-xs font-semibold text-ink">
                            Cashless Approval Memo
                          </label>
                          <pre className="mt-1 whitespace-pre-wrap rounded border border-borderSubtle bg-canvas p-2.5 font-mono text-xs text-ink">
                            {clinicalAudit.draft_approval_memo}
                          </pre>
                        </div>

                        {/* Bilingual Patient Out-of-Pocket Explainer + Gemini TTS Playback */}
                        {ttsError && (
                          <div className="rounded border border-rose-border bg-rose-bg px-3 py-1.5 text-xs text-rose-text">
                            {ttsError}
                          </div>
                        )}
                        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                          <div className="rounded border border-sage-border bg-sage-bg p-3 text-xs text-sage-text">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold">
                                Patient Discharge Counter Explainer (English)
                              </span>
                              <button
                                type="button"
                                disabled={!claimId || ttsBusyLang !== null}
                                onClick={() => playPatientAudio("en")}
                                className="flex items-center gap-1 rounded border border-sage-border bg-surface px-2 py-0.5 text-[11px] font-semibold text-sage-text hover:opacity-85 disabled:opacity-50"
                              >
                                <Volume2 className="h-3 w-3" />
                                {ttsBusyLang === "en" ? "Generating..." : "Listen (EN)"}
                              </button>
                            </div>
                            <p className="mt-1.5 leading-relaxed">
                              {clinicalAudit.patient_summary_english}
                            </p>
                          </div>
                          <div className="rounded border border-sky-border bg-sky-bg p-3 text-xs text-sky-text">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold">
                                रोगी परिवार सहायता विवरण (Hindi Summary)
                              </span>
                              <button
                                type="button"
                                disabled={!claimId || ttsBusyLang !== null}
                                onClick={() => playPatientAudio("hi")}
                                className="flex items-center gap-1 rounded border border-sky-border bg-surface px-2 py-0.5 text-[11px] font-semibold text-sky-text hover:opacity-85 disabled:opacity-50"
                              >
                                <Volume2 className="h-3 w-3" />
                                {ttsBusyLang === "hi" ? "Generating..." : "सुनें (HI)"}
                              </button>
                            </div>
                            <p className="mt-1.5 leading-relaxed">
                              {clinicalAudit.patient_summary_hindi}
                            </p>
                          </div>
                        </div>
                      </>
                    )}
                  </div>
                )}

                {rightTab === "copilot" && (
                  <div className="flex h-full flex-col">
                    <div className="mb-2.5 flex flex-wrap gap-1.5">
                      {[
                        "Why were Pharmacy & Implants exempted from the 50% room proportionate cut?",
                        "List all PPN SOC tariff & unbundling overcharges for hospital billing desk negotiation.",
                        "Draft a polite WhatsApp summary in Hindi + English explaining the out-of-pocket amount.",
                      ].map((qp) => (
                        <button
                          key={qp}
                          type="button"
                          disabled={!claimId || copilotBusy}
                          onClick={() => sendCopilotMessage(qp)}
                          className="rounded border border-borderSubtle bg-canvas px-2.5 py-1 text-[11px] text-ink-muted hover:border-teal-border hover:text-teal-accent"
                        >
                          {qp}
                        </button>
                      ))}
                    </div>

                    <div className="flex-1 space-y-2.5 overflow-y-auto rounded border border-borderSubtle bg-canvas p-3">
                      {chatHistory.length === 0 ? (
                        <div className="flex h-full flex-col items-center justify-center text-center text-xs text-ink-faint">
                          <MessageSquare className="mb-2 h-5 w-5 text-teal-accent" />
                          Stateful Gemini 4 Neon Copilot (chained via{" "}
                          <code>previous_interaction_id</code>). Ask any clinical, policy, or billing follow-up.
                        </div>
                      ) : (
                        chatHistory.map((m, idx) => (
                          <div
                            key={idx}
                            className={`rounded border p-2.5 text-xs leading-relaxed ${
                              m.role === "user"
                                ? "ml-10 border-teal-border bg-teal-bg text-ink"
                                : "mr-6 border-borderSubtle bg-surface text-ink"
                            }`}
                          >
                            <div className="mb-0.5 text-[10px] font-bold uppercase text-ink-faint">
                              {m.role === "user" ? "Adjudicator" : "ClaimLens Copilot (Neon)"}
                            </div>
                            <div className="whitespace-pre-wrap">{m.text}</div>
                          </div>
                        ))
                      )}
                    </div>

                    <div className="mt-2.5 flex gap-2">
                      <input
                        type="text"
                        placeholder={
                          claimId
                            ? "Ask about clauses, overrides, or hospital query..."
                            : "Run a claim packet first to enable stateful Copilot..."
                        }
                        disabled={!claimId || copilotBusy}
                        value={copilotInput}
                        onChange={(e) => setCopilotInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") sendCopilotMessage();
                        }}
                        className="flex-1 rounded border border-borderSubtle bg-canvas px-3 py-2 text-xs text-ink"
                      />
                      <button
                        type="button"
                        disabled={!claimId || copilotBusy}
                        onClick={() => sendCopilotMessage()}
                        className="flex items-center gap-1.5 rounded border border-teal-accent bg-teal-accent px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-hover disabled:opacity-50"
                      >
                        <Send className="h-3.5 w-3.5" />
                        {copilotBusy ? "Thinking..." : "Ask"}
                      </button>
                    </div>
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

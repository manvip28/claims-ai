"use client";

import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Calculator,
  CheckCircle2,
  FileSearch,
  ShieldAlert,
  Upload,
} from "lucide-react";
import PdfEvidenceViewer from "./PdfEvidenceViewer";
import { PolicyRedFlag, PolicyXRayReport } from "@/lib/types";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE || "http://localhost:8000";

function formatINR(val: number): string {
  return `₹${Math.round(val).toLocaleString("en-IN")}`;
}

const DECISION_FLAG_LABELS: Record<string, string> = {
  has_room_rent_cap: "Room Rent Cap",
  has_proportionate_deduction: "Proportionate Deduction",
  has_copay_clause: "Mandatory Co-Pay",
  has_disease_sublimits: "Disease Sub-Limits",
  includes_consumables_cover: "Consumables Rider",
};

export default function CustomerShield() {
  const [subTab, setSubTab] = useState<"xray" | "simulator">("xray");
  const [policies, setPolicies] = useState<any[]>([]);
  const [hospitals, setHospitals] = useState<any[]>([]);

  // Option 1: Policy X-Ray state
  const [xrayLoading, setXrayLoading] = useState(false);
  const [xrayError, setXrayError] = useState<string | null>(null);
  const [xrayReport, setXrayReport] = useState<PolicyXRayReport | null>(null);
  const [policyPdfUrl, setPolicyPdfUrl] = useState<string | null>(null);
  const [policyFilename, setPolicyFilename] = useState<string>("");
  const [activeHighlight, setActiveHighlight] = useState<{
    pageNumber: number;
    box2d?: number[];
    label?: string;
  } | null>(null);

  // Option 2: Pre-Admission Cost Simulator state
  const [simPolicyId, setSimPolicyId] = useState("POL_GOLD_5L");
  const [simHospitalId, setSimHospitalId] = useState("APOLLO_METRO_01");
  const [simProcedure, setSimProcedure] = useState("Laparoscopic Appendectomy");
  const [simIcd10, setSimIcd10] = useState("K35.80");
  const [simStayDays, setSimStayDays] = useState(3);
  const [simEstimate, setSimEstimate] = useState(150000);
  const [simRoomRent, setSimRoomRent] = useState(10000);
  const [simResult, setSimResult] = useState<any | null>(null);
  const [simLoading, setSimLoading] = useState(false);

  const loadCatalog = async () => {
    try {
      const res = await fetch(`${API_BASE}/api/customer/catalog`);
      if (!res.ok) return;
      const data = await res.json();
      setPolicies(data.policies || []);
      setHospitals(data.hospitals || []);
    } catch {
      // backend offline until started
    }
  };

  useEffect(() => {
    loadCatalog();
  }, []);

  const runPolicyXRay = async (file: File | null, useSample: boolean) => {
    setXrayLoading(true);
    setXrayError(null);
    try {
      const fd = new FormData();
      fd.append("use_sample", String(useSample));
      if (file) fd.append("file", file);

      const res = await fetch(`${API_BASE}/api/customer/policy-xray`, {
        method: "POST",
        body: fd,
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Policy X-Ray failed");

      setXrayReport(data.report);
      setPolicyPdfUrl(`${API_BASE}${data.pdf_url}`);
      setPolicyFilename(data.pdf_filename);
      await loadCatalog();
    } catch (err: any) {
      setXrayError(err.message || "Failed to analyze policy PDF");
    } finally {
      setXrayLoading(false);
    }
  };

  const runSimulator = async (overridePolicyId?: string) => {
    setSimLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/customer/simulate`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          policy_id: overridePolicyId || simPolicyId,
          hospital_id: simHospitalId,
          planned_procedure_name: simProcedure,
          icd10_code: simIcd10,
          stay_days: Number(simStayDays),
          estimated_total_bill: Number(simEstimate),
          chosen_daily_room_rent: Number(simRoomRent),
        }),
      });
      const data = await res.json();
      if (res.ok) setSimResult(data);
    } finally {
      setSimLoading(false);
    }
  };

  useEffect(() => {
    if (subTab === "simulator" && !simResult) {
      runSimulator();
    }
  }, [subTab]);

  const severityStyles = (sev: PolicyRedFlag["severity"]) => {
    if (sev === "critical") return "border-rose-border bg-rose-bg text-rose-text";
    if (sev === "watchout") return "border-ochre-border bg-ochre-bg text-ochre-text";
    return "border-sage-border bg-sage-bg text-sage-text";
  };

  return (
    <div className="mx-auto max-w-[1440px] px-5 py-5">
      {/* Policy Tools Mode Switcher */}
      <div className="mb-5 flex flex-wrap items-center justify-between gap-3 rounded-md border border-borderSubtle bg-surface p-3.5">
        <div>
          <h2 className="text-sm font-semibold text-ink">
            Policy Ingestion X-Ray &amp; Pre-Admission Room Simulator
          </h2>
          <p className="text-xs text-ink-muted">
            Upload any retail policy PDF to extract clause-anchored rules directly into the adjudication engine, or simulate room-upgrade deductions before admission.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setSubTab("xray")}
            className={`flex items-center gap-1.5 rounded border px-3.5 py-1.5 text-xs font-semibold transition-colors ${
              subTab === "xray"
                ? "border-teal-accent bg-teal-accent text-white"
                : "border-borderSubtle bg-canvas text-ink hover:bg-surface"
            }`}
          >
            <FileSearch className="h-3.5 w-3.5" />
            Policy Fine-Print X-Ray
          </button>
          <button
            type="button"
            onClick={() => setSubTab("simulator")}
            className={`flex items-center gap-1.5 rounded border px-3.5 py-1.5 text-xs font-semibold transition-colors ${
              subTab === "simulator"
                ? "border-teal-accent bg-teal-accent text-white"
                : "border-borderSubtle bg-canvas text-ink hover:bg-surface"
            }`}
          >
            <Calculator className="h-3.5 w-3.5" />
            Pre-Admission Room Simulator
          </button>
        </div>
      </div>

      {subTab === "xray" ? (
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          {/* Left: Policy PDF Viewer */}
          <div className="h-[740px] lg:col-span-5">
            <PdfEvidenceViewer
              pdfUrl={policyPdfUrl}
              filename={policyFilename}
              activeHighlight={activeHighlight}
            />
          </div>

          {/* Right: Policy Upload + Red-Flag Report */}
          <div className="flex flex-col gap-4 lg:col-span-7">
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-borderSubtle bg-surface p-4">
              <div className="flex flex-wrap items-center gap-2.5">
                <button
                  type="button"
                  disabled={xrayLoading}
                  onClick={() => runPolicyXRay(null, true)}
                  className="rounded border border-teal-accent bg-teal-accent px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-hover disabled:opacity-50"
                >
                  {xrayLoading ? "Running Gemini Decision 1 + Neon X-Ray..." : "Audit Sample Retail Policy PDF (₹5L Gold)"}
                </button>

                <label className="flex cursor-pointer items-center gap-1.5 rounded border border-borderSubtle bg-canvas px-3.5 py-2 text-xs font-medium text-ink hover:bg-surface">
                  <Upload className="h-3.5 w-3.5 text-teal-accent" />
                  Upload Customer Policy PDF
                  <input
                    type="file"
                    accept="application/pdf"
                    className="hidden"
                    onChange={(e) => {
                      const f = e.target.files?.[0];
                      if (f) runPolicyXRay(f, false);
                    }}
                  />
                </label>
              </div>

              {xrayReport && (
                <button
                  type="button"
                  onClick={() => {
                    setSimPolicyId(xrayReport.policy_id);
                    setSubTab("simulator");
                    runSimulator(xrayReport.policy_id);
                  }}
                  className="rounded border border-teal-border bg-teal-bg px-3 py-1.5 text-xs font-semibold text-teal-accent hover:bg-surface"
                >
                  Simulate Hospital Bill With This Policy →
                </button>
              )}
            </div>

            {xrayError && (
              <div className="rounded-md border border-rose-border bg-rose-bg p-3 text-xs text-rose-text">
                {xrayError}
              </div>
            )}

            {xrayReport ? (
              <div className="space-y-4">
                {/* Summary Strip */}
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-md border border-borderSubtle bg-surface p-3">
                    <div className="text-[11px] text-ink-faint">Policy Analyzed</div>
                    <div className="mt-0.5 truncate text-xs font-semibold text-ink">
                      {xrayReport.policy_name}
                    </div>
                  </div>
                  <div className="rounded-md border border-borderSubtle bg-surface p-3">
                    <div className="text-[11px] text-ink-faint">Base Sum Insured</div>
                    <div className="mt-0.5 text-sm font-bold tabular-nums text-ink">
                      {formatINR(xrayReport.base_sum_insured)}
                    </div>
                  </div>
                  <div className="rounded-md border border-ochre-border bg-ochre-bg p-3">
                    <div className="text-[11px] text-ochre-text">Friendliness Score</div>
                    <div className="mt-0.5 text-sm font-bold tabular-nums text-ochre-text">
                      {xrayReport.policy_friendliness_score}% / 100
                    </div>
                  </div>
                  <div className="rounded-md border border-sky-border bg-sky-bg p-3">
                    <div className="text-[11px] text-sky-text">Audit Latency</div>
                    <div className="mt-0.5 text-sm font-bold tabular-nums text-sky-text">
                      {(xrayReport.latency_ms / 1000).toFixed(1)}s
                    </div>
                  </div>
                </div>

                {/* Decision 1 Instant Trap Pills */}
                <div className="rounded-md border border-borderSubtle bg-surface p-4">
                  <div className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-ink-muted">
                    Gemini Decision 1 — Calibrated Fine-Print Trap Scan
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {Object.entries(xrayReport.decision_flags).map(([k, v]) => {
                      const isPositive = v.probability_yes >= 0.5;
                      const isGoodKey = k === "includes_consumables_cover";
                      const bad = isGoodKey ? !isPositive : isPositive;
                      return (
                        <span
                          key={k}
                          className={`rounded border px-2.5 py-1 text-xs font-medium tabular-nums ${
                            bad
                              ? "border-rose-border bg-rose-bg text-rose-text"
                              : "border-sage-border bg-sage-bg text-sage-text"
                          }`}
                        >
                          {DECISION_FLAG_LABELS[k] || k.replaceAll("_", " ")}:{" "}
                          {isPositive ? "Yes" : "No"} ({Math.round(v.confidence * 100)}% conf)
                        </span>
                      );
                    })}
                  </div>
                </div>

                {/* Red Flags List (Click to Highlight on PDF) */}
                <div className="rounded-md border border-borderSubtle bg-surface p-4">
                  <div className="mb-3 text-xs font-semibold uppercase tracking-wide text-ink-muted">
                    Things Customer Must Know (Click Any Clause to Highlight Policy PDF)
                  </div>
                  <div className="space-y-2.5">
                    {xrayReport.red_flags.map((rf) => (
                      <div
                        key={rf.flag_id}
                        onClick={() => {
                          if (rf.evidence) {
                            setActiveHighlight({
                              pageNumber: rf.evidence.page_number,
                              box2d: rf.evidence.box_2d,
                              label: rf.title,
                            });
                          }
                        }}
                        className={`cursor-pointer rounded-md border p-3 transition-opacity hover:opacity-90 ${severityStyles(
                          rf.severity
                        )}`}
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-xs font-bold">{rf.title}</span>
                          <span className="rounded border border-current/25 px-1.5 py-0.5 text-[10px] font-semibold uppercase">
                            {rf.clause_citation}
                            {rf.evidence ? ` • P${rf.evidence.page_number}` : ""}
                          </span>
                        </div>
                        <p className="mt-1 text-xs">{rf.what_it_means_for_customer}</p>
                        <p className="mt-1 text-[11px] font-medium opacity-90">
                          Impact Example: {rf.financial_impact_example}
                        </p>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Waiting Period Unlock Timeline */}
                <div className="rounded-md border border-borderSubtle bg-surface p-4">
                  <div className="mb-2.5 text-xs font-semibold uppercase tracking-wide text-ink-muted">
                    Waiting-Period Unlock Calendar
                  </div>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                    {xrayReport.waiting_period_timeline.map((m) => (
                      <div
                        key={m.milestone_name}
                        className={`rounded border p-2.5 text-xs ${
                          m.is_cleared
                            ? "border-sage-border bg-sage-bg text-sage-text"
                            : "border-ochre-border bg-ochre-bg text-ochre-text"
                        }`}
                      >
                        <div className="flex items-center justify-between font-semibold">
                          <span>{m.milestone_name}</span>
                          <span className="tabular-nums">{m.unlock_date}</span>
                        </div>
                        <div className="mt-0.5 text-[11px] opacity-90">
                          {m.is_cleared ? "CLEARED" : "LOCKED"} — {m.covered_conditions}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                {/* Plain-Language Bilingual Summary */}
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-md border border-borderSubtle bg-surface p-3.5">
                    <div className="mb-1 text-[11px] font-semibold uppercase text-ink-muted">
                      Plain-English Customer Advice
                    </div>
                    <p className="text-xs leading-relaxed text-ink">{xrayReport.summary_english}</p>
                  </div>
                  <div className="rounded-md border border-borderSubtle bg-surface p-3.5">
                    <div className="mb-1 text-[11px] font-semibold uppercase text-ink-muted">
                      ग्राहक सारांश (Hindi Summary)
                    </div>
                    <p className="text-xs leading-relaxed text-ink">{xrayReport.summary_hindi}</p>
                  </div>
                </div>
              </div>
            ) : (
              <div className="flex h-[540px] flex-col items-center justify-center rounded-md border border-borderSubtle bg-surface p-8 text-center">
                <ShieldAlert className="mb-3 h-8 w-8 text-teal-accent" />
                <p className="text-sm font-semibold text-ink">
                  Upload Any Health Insurance Policy PDF for a Fine-Print Trap X-Ray
                </p>
                <p className="mt-1 max-w-md text-xs text-ink-muted">
                  Gemini Decision 1 + Gemini 4 Neon scan every clause for room-rent caps, cascading proportionate deductions, zone co-pays, cataract/hernia sub-limits, and waiting periods.
                </p>
              </div>
            )}
          </div>
        </div>
      ) : (
        /* Option 2: Pre-Admission Cost & Room Simulator */
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
          <div className="space-y-4 rounded-md border border-borderSubtle bg-surface p-4 lg:col-span-4">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
              Planned Admission Inputs
            </h3>

            <div>
              <label className="block text-xs font-medium text-ink">Select Policy</label>
              <select
                value={simPolicyId}
                onChange={(e) => setSimPolicyId(e.target.value)}
                className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs text-ink"
              >
                {policies.length > 0 ? (
                  policies.map((p) => (
                    <option key={p.policy_id} value={p.policy_id}>
                      {p.policy_name} ({p.source_type === "customer_uploaded" ? "Uploaded" : "Preset"})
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
              <label className="block text-xs font-medium text-ink">Network Hospital</label>
              <select
                value={simHospitalId}
                onChange={(e) => setSimHospitalId(e.target.value)}
                className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs text-ink"
              >
                {hospitals.length > 0 ? (
                  hospitals.map((h) => (
                    <option key={h.hospital_id} value={h.hospital_id}>
                      {h.hospital_name}
                    </option>
                  ))
                ) : (
                  <option value={simHospitalId}>{simHospitalId}</option>
                )}
              </select>
            </div>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-xs font-medium text-ink">Planned Procedure</label>
                <input
                  type="text"
                  value={simProcedure}
                  onChange={(e) => setSimProcedure(e.target.value)}
                  placeholder="e.g. Laparoscopic Appendectomy"
                  className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs text-ink"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink">ICD-10 Code</label>
                <input
                  type="text"
                  list="icd10-presets"
                  value={simIcd10}
                  onChange={(e) => {
                    const code = e.target.value.toUpperCase();
                    setSimIcd10(code);
                    if (code === "K35.80") setSimProcedure("Laparoscopic Appendectomy");
                    if (code === "K81.0") setSimProcedure("Laparoscopic Cholecystectomy");
                    if (code === "H25.9") setSimProcedure("Cataract Phacoemulsification");
                    if (code === "A97.1") setSimProcedure("Severe Dengue Management");
                  }}
                  className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs font-mono text-ink"
                />
                <datalist id="icd10-presets">
                  <option value="K35.80">Appendectomy</option>
                  <option value="K81.0">Cholecystectomy / Gallstones</option>
                  <option value="H25.9">Cataract Surgery</option>
                  <option value="A97.1">Severe Dengue</option>
                  <option value="K40.90">Inguinal Hernia</option>
                </datalist>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-2.5">
              <div>
                <label className="block text-xs font-medium text-ink">Stay (Days)</label>
                <input
                  type="number"
                  min={1}
                  max={60}
                  value={simStayDays}
                  onChange={(e) => setSimStayDays(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs tabular-nums text-ink"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink">Hospital Est. (₹)</label>
                <input
                  type="number"
                  step={5000}
                  value={simEstimate}
                  onChange={(e) => setSimEstimate(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs tabular-nums text-ink"
                />
              </div>
              <div>
                <label className="block text-xs font-medium text-ink">Room / Day (₹)</label>
                <input
                  type="number"
                  step={500}
                  value={simRoomRent}
                  onChange={(e) => setSimRoomRent(Number(e.target.value))}
                  className="mt-1 w-full rounded border border-borderSubtle bg-canvas px-2.5 py-2 text-xs tabular-nums text-ink"
                />
              </div>
            </div>

            <button
              type="button"
              onClick={() => runSimulator()}
              disabled={simLoading}
              className="w-full rounded border border-teal-accent bg-teal-accent py-2 text-xs font-semibold text-white hover:bg-teal-hover"
            >
              {simLoading ? "Calculating..." : "Calculate Exact Out-of-Pocket Impact"}
            </button>
          </div>

          <div className="space-y-4 lg:col-span-8">
            {simResult && (
              <>
                <div
                  className={`rounded-md border p-4 ${
                    simResult.extra_penalty_from_room_upgrade > 0
                      ? "border-rose-border bg-rose-bg text-rose-text"
                      : "border-sage-border bg-sage-bg text-sage-text"
                  }`}
                >
                  <div className="flex items-start gap-2.5">
                    {simResult.extra_penalty_from_room_upgrade > 0 ? (
                      <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
                    ) : (
                      <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />
                    )}
                    <div>
                      <p className="text-xs font-bold">{simResult.recommendation_headline}</p>
                      <p className="mt-1 text-[11px] opacity-90">
                        Policy Eligible Room Cap: {formatINR(simResult.eligible_daily_room_limit)}/day
                      </p>
                    </div>
                  </div>
                </div>

                {/* Side-by-Side Comparison Cards */}
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {[simResult.stay_within_cap, simResult.chosen_room_scenario].map(
                    (sc: any, idx: number) => (
                      <div
                        key={sc.scenario_label}
                        className={`rounded-md border bg-surface p-4 ${
                          idx === 0 ? "border-sage-border" : "border-borderSubtle"
                        }`}
                      >
                        <div className="flex items-center justify-between">
                          <span className="text-xs font-bold text-ink">{sc.scenario_label}</span>
                          {idx === 0 && (
                            <span className="rounded border border-sage-border bg-sage-bg px-2 py-0.5 text-[10px] font-semibold text-sage-text">
                              Recommended
                            </span>
                          )}
                        </div>

                        <div className="mt-3 space-y-2 border-t border-borderSubtle pt-3 text-xs tabular-nums">
                          <div className="flex justify-between text-ink-muted">
                            <span>Estimated Hospital Bill</span>
                            <span className="font-medium text-ink">{formatINR(sc.gross_estimate)}</span>
                          </div>
                          <div className="flex justify-between text-rose-text">
                            <span>Room &amp; Cascading Proportionate Cut</span>
                            <span>− {formatINR(sc.room_and_proportionate_loss)}</span>
                          </div>
                          <div className="flex justify-between text-ochre-text">
                            <span>IRDAI Non-Payable Consumables</span>
                            <span>− {formatINR(sc.consumables_loss)}</span>
                          </div>
                          <div className="flex justify-between text-ink-muted">
                            <span>Sub-Limit / Co-Pay Cut</span>
                            <span>− {formatINR(sc.sublimit_or_copay_loss)}</span>
                          </div>

                          <div className="flex justify-between border-t border-borderSubtle pt-2 text-sm font-bold text-sage-text">
                            <span>Insurer Cashless Payout</span>
                            <span>{formatINR(sc.insurer_payable)}</span>
                          </div>
                          <div className="flex justify-between text-sm font-bold text-rose-text">
                            <span>Your Out-of-Pocket Cost</span>
                            <span>{formatINR(sc.customer_out_of_pocket)}</span>
                          </div>
                        </div>
                      </div>
                    )
                  )}
                </div>

                {/* Anti-Query Document Readiness Checklist */}
                <div className="rounded-md border border-borderSubtle bg-surface p-4">
                  <h4 className="text-xs font-semibold uppercase tracking-wide text-ink-muted">
                    Pre-Discharge Anti-Query Document Checklist (Prevent 3-Hour Counter Delays)
                  </h4>
                  <ul className="mt-2.5 space-y-1.5 text-xs text-ink">
                    {simResult.anti_query_document_checklist.map((docItem: string) => (
                      <li key={docItem} className="flex items-start gap-2">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-accent" />
                        <span>{docItem}</span>
                      </li>
                    ))}
                  </ul>
                  <p className="mt-3 border-t border-borderSubtle pt-2.5 text-[11px] text-ink-muted">
                    {simResult.preauth_timing_guidance}
                  </p>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

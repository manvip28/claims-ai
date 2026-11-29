"use client";

import React, { useState } from "react";
import { Building2, ShieldCheck, UserCheck } from "lucide-react";
import TpaWorkbench from "@/components/TpaWorkbench";
import CustomerShield from "@/components/CustomerShield";

export default function HomePage() {
  const [workspace, setWorkspace] = useState<"tpa" | "customer">("tpa");

  return (
    <div className="min-h-screen bg-canvas">
      {/* Clean Institutional Header — Zero Gradients, Zero Purple */}
      <header className="border-b border-borderSubtle bg-surface">
        <div className="mx-auto flex max-w-[1480px] flex-wrap items-center justify-between gap-3 px-5 py-3">
          <div className="flex items-center gap-2.5">
            <div className="flex h-8 w-8 items-center justify-center rounded border border-teal-border bg-teal-bg text-teal-accent">
              <ShieldCheck className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-sm font-bold tracking-tight text-ink">ClaimLens AI</h1>
                <span className="rounded border border-borderSubtle bg-canvas px-1.5 py-0.5 text-[10px] font-semibold text-ink-muted">
                  Gemini 4 + Decision 1 + Deterministic Engine
                </span>
              </div>
              <p className="text-[11px] text-ink-faint">
                Cashless Health Insurance Triage, Tariff Audit &amp; Policyholder Fine-Print Shield
              </p>
            </div>
          </div>

          {/* Workspace Switcher — TPA Desk Primary + Supporting Policy Tools */}
          <div className="flex items-center gap-1.5 rounded border border-borderSubtle bg-canvas p-1">
            <button
              type="button"
              onClick={() => setWorkspace("tpa")}
              className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-semibold transition-colors ${
                workspace === "tpa"
                  ? "bg-teal-accent text-white"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              <Building2 className="h-3.5 w-3.5" />
              TPA Adjudicator Desk
            </button>
            <button
              type="button"
              onClick={() => setWorkspace("customer")}
              className={`flex items-center gap-1.5 rounded px-3 py-1.5 text-xs font-medium transition-colors ${
                workspace === "customer"
                  ? "bg-teal-accent text-white"
                  : "text-ink-muted hover:text-ink"
              }`}
            >
              <UserCheck className="h-3.5 w-3.5" />
              Policy X-Ray &amp; Simulator
            </button>
          </div>
        </div>
      </header>

      <main>{workspace === "tpa" ? <TpaWorkbench /> : <CustomerShield />}</main>
    </div>
  );
}

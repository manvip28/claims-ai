"use client";

import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, FileText, ZoomIn, ZoomOut } from "lucide-react";
import { PageIndexEntry } from "@/lib/types";

interface ActiveHighlight {
  pageNumber: number;
  box2d?: number[]; // [y_min, x_min, y_max, x_max] normalized 0..1000
  label?: string;
}

interface PdfEvidenceViewerProps {
  pdfUrl: string | null;
  filename?: string;
  pageIndex?: PageIndexEntry[];
  activeHighlight?: ActiveHighlight | null;
}

const DOC_TYPE_LABELS: Record<string, string> = {
  DOC_DISCHARGE: "Discharge Summary",
  DOC_CLINICAL_NOTES: "Clinical / ER Notes",
  DOC_LAB_RADIOLOGY: "Lab & Radiology",
  DOC_OT_NOTES: "OT Notes",
  DOC_BILL_SUMMARY: "Itemized Bill",
  DOC_PHARMACY_IMPLANT: "Pharmacy / Implant",
  DOC_PREAUTH: "Pre-Auth Form",
  DOC_OTHER: "Attachment",
};

export default function PdfEvidenceViewer({
  pdfUrl,
  filename,
  pageIndex = [],
  activeHighlight,
}: PdfEvidenceViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [pageNum, setPageNum] = useState<number>(1);
  const [numPages, setNumPages] = useState<number>(1);
  const [scale, setScale] = useState<number>(1.15);
  const [canvasSize, setCanvasSize] = useState<{ width: number; height: number }>({
    width: 0,
    height: 0,
  });
  const [useFallbackFrame, setUseFallbackFrame] = useState<boolean>(false);

  useEffect(() => {
    if (activeHighlight?.pageNumber && activeHighlight.pageNumber >= 1) {
      setPageNum(activeHighlight.pageNumber);
    }
  }, [activeHighlight]);

  useEffect(() => {
    let cancelled = false;
    setPdfDoc(null);
    setPageNum(1);
    setUseFallbackFrame(false);

    if (!pdfUrl) return;

    (async () => {
      try {
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
        const loadingTask = pdfjs.getDocument(pdfUrl);
        const loaded = await loadingTask.promise;
        if (!cancelled) {
          setPdfDoc(loaded);
          setNumPages(loaded.numPages);
        }
      } catch {
        if (!cancelled) {
          setUseFallbackFrame(true);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [pdfUrl]);

  useEffect(() => {
    let cancelled = false;
    if (!pdfDoc || !canvasRef.current) return;

    (async () => {
      try {
        const safePage = Math.min(Math.max(1, pageNum), pdfDoc.numPages);
        const page = await pdfDoc.getPage(safePage);
        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        if (!canvas || cancelled) return;

        const ctx = canvas.getContext("2d");
        if (!ctx) return;

        canvas.width = viewport.width;
        canvas.height = viewport.height;
        setCanvasSize({ width: viewport.width, height: viewport.height });

        await page.render({ canvasContext: ctx, viewport }).promise;
      } catch {
        if (!cancelled) setUseFallbackFrame(true);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [pdfDoc, pageNum, scale]);

  if (!pdfUrl) {
    return (
      <div className="flex h-full flex-col items-center justify-center rounded-md border border-borderSubtle bg-surface p-8 text-center">
        <div className="mb-3 flex h-11 w-11 items-center justify-center rounded-md border border-borderSubtle bg-canvas text-ink-muted">
          <FileText className="h-5 w-5" />
        </div>
        <p className="text-sm font-medium text-ink">No Document Loaded</p>
        <p className="mt-1 max-w-xs text-xs text-ink-faint">
          Select one of the multi-page hospital packets above or upload a PDF to inspect clinical &amp; billing evidence with bounding-box anchors.
        </p>
      </div>
    );
  }

  const showBox =
    activeHighlight &&
    activeHighlight.pageNumber === pageNum &&
    Array.isArray(activeHighlight.box2d) &&
    activeHighlight.box2d.length === 4 &&
    canvasSize.width > 0 &&
    !(
      activeHighlight.box2d[0] === 0 &&
      activeHighlight.box2d[1] === 0 &&
      activeHighlight.box2d[2] === 1000 &&
      activeHighlight.box2d[3] === 1000
    );

  const [yMin, xMin, yMax, xMax] = activeHighlight?.box2d || [0, 0, 0, 0];
  const overlayStyle = showBox
    ? {
        top: `${(yMin / 1000) * canvasSize.height}px`,
        left: `${(xMin / 1000) * canvasSize.width}px`,
        height: `${Math.max(18, ((yMax - yMin) / 1000) * canvasSize.height)}px`,
        width: `${Math.max(40, ((xMax - xMin) / 1000) * canvasSize.width)}px`,
      }
    : undefined;

  return (
    <div className="flex h-full flex-col rounded-md border border-borderSubtle bg-surface">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-borderSubtle bg-canvas px-3 py-2">
        <div className="flex items-center gap-2 truncate">
          <FileText className="h-4 w-4 shrink-0 text-teal-accent" />
          <span className="truncate text-xs font-semibold text-ink">
            {filename || "Claim Packet.pdf"}
          </span>
        </div>

        <div className="flex items-center gap-1.5">
          <button
            type="button"
            onClick={() => setPageNum((p) => Math.max(1, p - 1))}
            disabled={pageNum <= 1}
            className="rounded border border-borderSubtle bg-surface p-1 text-ink-muted hover:bg-canvas disabled:opacity-40"
            title="Previous page"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </button>
          <span className="px-1.5 text-xs font-medium tabular-nums text-ink">
            Page {pageNum} / {numPages}
          </span>
          <button
            type="button"
            onClick={() => setPageNum((p) => Math.min(numPages, p + 1))}
            disabled={pageNum >= numPages}
            className="rounded border border-borderSubtle bg-surface p-1 text-ink-muted hover:bg-canvas disabled:opacity-40"
            title="Next page"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </button>

          <div className="mx-1 h-4 w-px bg-borderSubtle" />

          <button
            type="button"
            onClick={() => setScale((s) => Math.max(0.75, Number((s - 0.15).toFixed(2))))}
            className="rounded border border-borderSubtle bg-surface p-1 text-ink-muted hover:bg-canvas"
            title="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => setScale((s) => Math.min(2.0, Number((s + 0.15).toFixed(2))))}
            className="rounded border border-borderSubtle bg-surface p-1 text-ink-muted hover:bg-canvas"
            title="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Multi-Document Jump Pills */}
      {pageIndex.length > 0 && (
        <div className="flex items-center gap-1.5 overflow-x-auto border-b border-borderSubtle bg-surface px-3 py-1.5">
          {pageIndex.map((entry) => {
            const active = entry.page_number === pageNum;
            return (
              <button
                key={`${entry.page_number}-${entry.doc_type}`}
                type="button"
                onClick={() => setPageNum(entry.page_number)}
                className={`shrink-0 rounded border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                  active
                    ? "border-teal-border bg-teal-bg text-teal-accent"
                    : "border-borderSubtle bg-canvas text-ink-muted hover:text-ink"
                }`}
              >
                P{entry.page_number}: {DOC_TYPE_LABELS[entry.doc_type] || entry.title}
              </button>
            );
          })}
        </div>
      )}

      {/* Active Evidence Banner */}
      {activeHighlight?.label && (
        <div className="flex items-center justify-between border-b border-ochre-border bg-ochre-bg px-3 py-1.5 text-xs text-ochre-text">
          <span className="truncate font-medium">
            Anchored Evidence (Page {activeHighlight.pageNumber}): {activeHighlight.label}
          </span>
        </div>
      )}

      {/* Canvas or Native PDF Fallback */}
      <div className="relative flex-1 overflow-auto bg-[#EFEFEC] p-4">
        {useFallbackFrame ? (
          <iframe
            key={`${pdfUrl}#page=${pageNum}`}
            src={`${pdfUrl}#page=${pageNum}`}
            className="h-full min-h-[580px] w-full rounded border border-borderSubtle bg-surface"
            title="PDF Document Viewer"
          />
        ) : (
          <div className="mx-auto w-fit">
            <div className="relative shadow-sm">
              <canvas ref={canvasRef} className="block rounded-sm bg-white" />
              {showBox && overlayStyle && (
                <div
                  style={overlayStyle}
                  className="pointer-events-none absolute rounded-sm border-2 border-[#B45309] bg-[#FDE68A]/35 transition-all duration-200"
                />
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

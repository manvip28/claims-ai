"""Record a polished, studio-style 1440x900 live demo video of ClaimLens AI
with a smooth visible mouse cursor, click ripple animations, smooth scrolling,
and clean bottom step captions.

Requires:
  - Backend running on http://127.0.0.1:8000
  - Frontend running on http://localhost:3000
"""

from __future__ import annotations

import shutil
from pathlib import Path

from playwright.sync_api import Locator, Page, sync_playwright

ROOT_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT_DIR / "demo_video"
OUT_DIR.mkdir(parents=True, exist_ok=True)

OVERLAY_INIT_JS = """
(() => {
  if (document.getElementById('demo-cursor-overlay')) return;

  const style = document.createElement('style');
  style.textContent = `
    #demo-cursor-overlay {
      position: fixed;
      top: 0;
      left: 0;
      width: 28px;
      height: 28px;
      pointer-events: none;
      z-index: 2147483647;
      transform: translate(-100px, -100px);
      transition: transform 0.04s linear;
      filter: drop-shadow(0 2px 4px rgba(0,0,0,0.35));
    }
    .demo-click-ripple {
      position: fixed;
      width: 36px;
      height: 36px;
      margin-left: -18px;
      margin-top: -18px;
      border-radius: 9999px;
      border: 3px solid #0F766E;
      background: rgba(15, 118, 110, 0.22);
      pointer-events: none;
      z-index: 2147483646;
      animation: demoRippleAnim 0.55s ease-out forwards;
    }
    @keyframes demoRippleAnim {
      0% { transform: scale(0.35); opacity: 0.95; }
      100% { transform: scale(1.65); opacity: 0; }
    }
    #demo-caption-pill {
      position: fixed;
      bottom: 22px;
      left: 50%;
      transform: translateX(-50%);
      background: rgba(17, 24, 39, 0.90);
      color: #FAFAF9;
      padding: 9px 18px;
      border-radius: 9999px;
      font-family: ui-sans-serif, system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      font-size: 13px;
      font-weight: 600;
      letter-spacing: 0.01em;
      box-shadow: 0 8px 24px rgba(0,0,0,0.22);
      border: 1px solid rgba(255,255,255,0.14);
      pointer-events: none;
      z-index: 2147483645;
      opacity: 0;
      transition: opacity 0.25s ease;
      white-space: nowrap;
    }
  `;
  document.head.appendChild(style);

  const cursor = document.createElement('div');
  cursor.id = 'demo-cursor-overlay';
  cursor.innerHTML = `
    <svg width="26" height="26" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path d="M4 2.5L19.5 11.5L12.6 13.4L9.2 20.5L4 2.5Z" fill="#111827" stroke="#FFFFFF" stroke-width="1.8" stroke-linejoin="round"/>
    </svg>
  `;
  document.body.appendChild(cursor);

  const caption = document.createElement('div');
  caption.id = 'demo-caption-pill';
  document.body.appendChild(caption);

  window.__demoMoveCursor = (x, y) => {
    cursor.style.transform = `translate(${x}px, ${y}px)`;
  };
  window.__demoRipple = (x, y) => {
    const r = document.createElement('div');
    r.className = 'demo-click-ripple';
    r.style.left = `${x}px`;
    r.style.top = `${y}px`;
    document.body.appendChild(r);
    setTimeout(() => r.remove(), 600);
  };
  window.__demoCaption = (text) => {
    if (!text) {
      caption.style.opacity = '0';
      return;
    }
    caption.textContent = text;
    caption.style.opacity = '1';
  };
})();
"""


class SmoothPointer:
    def __init__(self, page: Page) -> None:
        self.page = page
        self.x = 720.0
        self.y = 450.0

    def install(self) -> None:
        self.page.evaluate(OVERLAY_INIT_JS)
        self.page.evaluate("([x, y]) => window.__demoMoveCursor(x, y)", [self.x, self.y])

    def caption(self, text: str) -> None:
        self.page.evaluate("(t) => window.__demoCaption && window.__demoCaption(t)", text)

    def move_to(self, tx: float, ty: float, steps: int = 24, step_ms: int = 16) -> None:
        sx, sy = self.x, self.y
        for i in range(1, steps + 1):
            t = i / steps
            # Smooth ease-in-out cubic
            ease = 3 * t * t - 2 * t * t * t
            cx = sx + (tx - sx) * ease
            cy = sy + (ty - sy) * ease
            self.page.mouse.move(cx, cy)
            self.page.evaluate("([x, y]) => window.__demoMoveCursor(x, y)", [cx, cy])
            self.page.wait_for_timeout(step_ms)
        self.x, self.y = tx, ty

    def click_locator(self, loc: Locator, pause_after_ms: int = 1600) -> None:
        loc.scroll_into_view_if_needed()
        self.page.wait_for_timeout(250)
        box = loc.bounding_box()
        if not box:
            loc.click()
            self.page.wait_for_timeout(pause_after_ms)
            return
        tx = box["x"] + box["width"] / 2
        ty = box["y"] + box["height"] / 2
        self.move_to(tx, ty)
        self.page.evaluate("([x, y]) => window.__demoRipple(x, y)", [tx, ty])
        self.page.mouse.click(tx, ty)
        self.page.wait_for_timeout(pause_after_ms)

    def hover_locator(self, loc: Locator, pause_ms: int = 900) -> None:
        box = loc.bounding_box()
        if not box:
            return
        self.move_to(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        self.page.wait_for_timeout(pause_ms)


def main() -> None:
    console_errors: list[str] = []
    page_errors: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            record_video_dir=str(OUT_DIR),
            record_video_size={"width": 1440, "height": 900},
        )
        page = context.new_page()
        page.on(
            "console",
            lambda msg: console_errors.append(msg.text)
            if msg.type == "error" and "favicon" not in msg.text.lower()
            else None,
        )
        page.on("pageerror", lambda err: page_errors.append(str(err)))

        ptr = SmoothPointer(page)

        print("1. Opening ClaimLens AI...", flush=True)
        page.goto("http://localhost:3000", wait_until="networkidle")
        ptr.install()
        ptr.caption("ClaimLens AI — Neuro-Symbolic TPA Cashless Adjudication Workbench")
        page.wait_for_timeout(1800)

        # 2. Load saved Case 1 (Rohan Mehta) from Recent Claims
        print("2. Loading persisted Case 1 (Rohan Mehta)...", flush=True)
        ptr.caption("1. Loading Persisted 6-Page Hospital Packet (Rohan Mehta • Acute Appendicitis)")
        recent_select = page.locator("select[title*='Reload a previously adjudicated claim']")
        recent_select.wait_for(state="visible", timeout=15000)
        ptr.hover_locator(recent_select, pause_ms=600)

        options = recent_select.locator("option").all()
        target_val = None
        for opt in options:
            txt = (opt.text_content() or "").strip()
            val = opt.get_attribute("value") or ""
            if val and "Rohan Mehta" in txt:
                target_val = val
                break
        if not target_val and len(options) > 1:
            target_val = options[1].get_attribute("value")
        assert target_val, "No saved claims found!"

        box = recent_select.bounding_box()
        if box:
            page.evaluate(
                "([x, y]) => window.__demoRipple(x, y)",
                [box["x"] + box["width"] / 2, box["y"] + box["height"] / 2],
            )
        recent_select.select_option(target_val)
        page.wait_for_timeout(2400)

        # 3. Click deducted rows to pulse PDF bounding-box evidence anchors
        print("3. Clicking deducted line items for PDF bounding-box highlights...", flush=True)
        ptr.caption("2. Click Any Deducted Bill Row → Exact PDF Bounding-Box Evidence Highlight")
        clicked = 0
        for row in page.locator("tbody tr").all():
            txt = (row.text_content() or "").upper()
            if any(k in txt for k in ("DELUXE", "GLV", "USG", "PULSE", "ADMN")):
                ptr.click_locator(row, pause_after_ms=2000)
                clicked += 1
                if clicked >= 2:
                    break

        # 4. Toggle Consumables Rider ON for 0ms deterministic recalculation
        print("4. Toggling Consumables Rider ON (0ms recalculation)...", flush=True)
        ptr.caption("3. Human-in-the-Loop Control: Toggle Consumables Rider ON → 0ms Recalculation")
        rider_btn = page.get_by_text("Consumables Rider", exact=False).first
        if rider_btn.is_visible():
            ptr.click_locator(rider_btn, pause_after_ms=2200)

        # 5. Tab 2: Clinical & PED Audit
        print("5. Opening Tab 2: Clinical & PED Audit...", flush=True)
        ptr.caption("4. Gemini Decision 1 Document Gates + Clinical Cross-Audit Findings")
        ptr.click_locator(page.get_by_role("button", name="2. Clinical & PED Audit"), pause_after_ms=2500)

        # 6. Tab 3: Sign-Off, Query Letter & Bilingual Patient Card
        print("6. Opening Tab 3: Sign-Off & Bilingual Patient Card...", flush=True)
        ptr.caption("5. Explicit Human Sign-Off, Hospital Query Letter & Bilingual Audio Summary")
        ptr.click_locator(
            page.get_by_role("button", name="3. Sign-Off, Query & Patient Card"),
            pause_after_ms=1600,
        )

        approve_btn = page.get_by_role("button", name="Approve & Sign Off Settlement")
        if approve_btn.is_visible():
            ptr.click_locator(approve_btn, pause_after_ms=1600)

        explainer = page.locator("text=Patient Discharge Counter Explainer")
        if explainer.is_visible():
            explainer.scroll_into_view_if_needed()
            ptr.hover_locator(explainer, pause_ms=2000)

        # 7. Tab 4: Adjudicator Copilot
        print("7. Asking Live Adjudicator Copilot...", flush=True)
        ptr.caption("6. Live Adjudicator Copilot — Clause-Cited Policy & Tariff Q&A")
        ptr.click_locator(page.get_by_role("button", name="4. Adjudicator Copilot"), pause_after_ms=1000)
        prompt_btn = page.get_by_role(
            "button",
            name="Why were Pharmacy & Implants exempted from the 50% room proportionate cut?",
        )
        if prompt_btn.is_visible():
            ptr.click_locator(prompt_btn, pause_after_ms=600)
            try:
                page.locator("text=ClaimLens Copilot").wait_for(state="visible", timeout=35000)
                page.wait_for_timeout(2800)
            except Exception:
                page.wait_for_timeout(2000)

        # 8. Switch to Policy X-Ray & Simulator -> Run Live Policy X-Ray -> Highlight Red Flag -> Simulate
        print("8. Running live Policy Fine-Print X-Ray & Room Simulator...", flush=True)
        ptr.caption("7. Policy Fine-Print X-Ray: Audit Any Retail Policy PDF for Hidden Traps")
        ptr.click_locator(page.get_by_role("button", name="Policy X-Ray & Simulator"), pause_after_ms=1200)

        audit_policy_btn = page.get_by_role("button", name="Audit Sample Retail Policy PDF (₹5L Gold)")
        if audit_policy_btn.is_visible():
            ptr.click_locator(audit_policy_btn, pause_after_ms=600)
            try:
                page.locator("text=Things Customer Must Know").wait_for(state="visible", timeout=45000)
                page.wait_for_timeout(1800)

                # Click first red flag card to highlight the exact fine-print clause on the Policy PDF
                ptr.caption("8. Click Any Policy Red Flag → Exact Fine-Print Clause Highlighted on PDF")
                first_flag = page.locator("text=Impact Example:").first
                if first_flag.is_visible():
                    ptr.click_locator(first_flag, pause_after_ms=2200)

                # Scroll to Waiting-Period Unlock Calendar briefly
                cal = page.locator("text=Waiting-Period Unlock Calendar")
                if cal.is_visible():
                    cal.scroll_into_view_if_needed()
                    ptr.hover_locator(cal, pause_ms=1600)

                # Flow directly into the Room Simulator using the newly audited policy!
                sim_cta = page.get_by_role("button", name="Simulate Hospital Bill With This Policy →")
                if sim_cta.is_visible():
                    ptr.caption("9. Auto-Saved to DB → Pre-Admission Room-Upgrade Trap Simulator")
                    ptr.click_locator(sim_cta, pause_after_ms=3000)
                else:
                    ptr.click_locator(
                        page.get_by_role("button", name="Pre-Admission Room Simulator"),
                        pause_after_ms=2800,
                    )
            except Exception:
                ptr.caption("8. Pre-Admission Room-Upgrade Trap Simulator")
                ptr.click_locator(
                    page.get_by_role("button", name="Pre-Admission Room Simulator"),
                    pause_after_ms=2800,
                )
        else:
            ptr.click_locator(
                page.get_by_role("button", name="Pre-Admission Room Simulator"),
                pause_after_ms=2800,
            )

        ptr.caption("ClaimLens AI — Ready for Live TPA Cashless Adjudication")
        page.wait_for_timeout(1400)

        video_path = page.video.path() if page.video else None
        context.close()
        browser.close()

    if video_path and Path(video_path).exists():
        final_path = OUT_DIR / "claimlens_live_demo.webm"
        shutil.move(video_path, final_path)
        size_kb = final_path.stat().st_size / 1024
        print(f"\nDEMO VIDEO SAVED: {final_path} ({size_kb:.1f} KB)", flush=True)

    print(f"Console errors: {len(console_errors)}", flush=True)
    print(f"Page errors: {len(page_errors)}", flush=True)


if __name__ == "__main__":
    main()

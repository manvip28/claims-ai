# ClaimLens AI

**Neuro-Symbolic Cashless Pre-Authorization, Discharge Triage & Customer Policy Shield**  
Built for the **Build with Gemini 4 Hackathon** (`gemini-decision-1` + `gemini-4-hydrogen` + `gemini-4-neon` + 7-Step Deterministic Financial Waterfall).

## Quick Start

### 1. Configure Environment
Copy `.env.example` to `.env` and set your Google AI Studio API key:
```bash
cp .env.example .env
# Edit .env -> GEMINI_API_KEY=your_key_here
```

### 2. Backend & Sample Multi-Document PDFs
```bash
py -m pip install -r backend/requirements.txt
py scripts/generate_samples.py
py -m pytest tests/ -v
py -m uvicorn backend.main:app --reload --port 8000
```

### 3. Frontend (Next.js Adjudicator Workbench & Customer Shield)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:3000` to switch between:
- **TPA Adjudicator Desk:** Multi-stage cashless adjudication (`Pre-Auth`, `Enhancement`, `Query Loop`, `Final Discharge`), progressive SSE streaming, `[y_min, x_min, y_max, x_max]` PDF evidence anchors, 0ms overrides, and stateful Gemini 4 Neon Copilot.
- **Customer Policy Shield:**
  - *Option 1:* Upload any retail policy PDF → Fine-Print Red-Flag X-Ray + Waiting-Period Unlock Calendar.
  - *Option 2:* Pre-Admission Room-Choice & Cascading Proportionate Deduction Simulator + Anti-Query Document Checklist.

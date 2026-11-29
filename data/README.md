# ClaimLens AI — Ready-to-Upload Demo Data (`E:\insurance-ai\data`)

Drag and drop any of these 5 PDFs directly into the ClaimLens AI UI:

| File | Upload Into | Stage / Policy | Key Demo Payoff |
| :--- | :--- | :--- | :--- |
| `01_tpa_discharge_appendectomy_room_upgrade.pdf` | **TPA Adjudicator Desk** | Final Discharge • `POL_GOLD_5L` | Deluxe room 50% proportionate cut (exempting pharmacy), IRDAI Lists I–IV, duplicate CBC, unbundled Pulse Ox, SOC tariff cap, 0ms Rider toggle |
| `02_tpa_preauth_cholecystitis_missing_docs.pdf` | **TPA Adjudicator Desk** | Pre-Auth • `POL_CARE_5L_FLEX` | Missing USG & Implant MRP sticker → `gemini-decision-1` routes to `query_missing_documents` + drafts Hospital Query Letter |
| `03_tpa_discharge_cataract_senior_ped.pdf` | **TPA Adjudicator Desk** | Final Discharge • `POL_SENIOR_5L` | Hidden PED (`HTN x 5 yrs`, `18 months vision blur`), 2-year waiting period blocker, ₹40k Cataract sub-limit + 20% Senior Co-Pay |
| `04_tpa_enhancement_dengue_icu_stay.pdf` | **TPA Adjudicator Desk** | Interim Enhancement • `POL_GOLD_5L` | ICU cap (₹14k vs ₹10k/day) tracked separately from Normal Ward (0% normal proportionate cut!), Pre-Auth ₹45k → Running Bill ₹1,19,900 delta |
| `05_customer_policy_suraksha_gold_5l_traps.pdf` | **Customer Policy Shield → Option 1** | Retail Policy PDF Upload | Flags room-rent trap, 15% co-pay, excluded consumables, Cataract sub-limit, builds Waiting-Period Unlock Calendar, saves to DB for Simulator |

See `demo_inputs_cheatsheet.json` for exact Customer Option 2 Simulator inputs and Adjudicator Copilot prompts.

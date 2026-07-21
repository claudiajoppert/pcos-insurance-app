# 🩺 Chronic Condition Insurance Guide

A single-page Streamlit app that turns a plain-English description of someone's health and financial situation into a cost-estimated insurance plan recommendation for people managing PCOS, prediabetes, or Type 2 diabetes.

**Problem:** ACA plan comparison tools rarely account for the actual out-of-pocket burden of a chronic metabolic condition — GLP-1 coverage, specialist access, and condition-specific utilization can swing the "cheapest" plan into the most expensive one. This app estimates that burden directly from a free-text description instead of a multi-page eligibility form.

## How it works

```mermaid
flowchart LR
    A["User free-text input\n(situation, income, state, conditions)"] --> B["Gemini 1.5 Flash\nextract_fields()"]
    B --> C["Structured JSON\nconditions, age, state,\nincome, GLP-1, specialist need"]
    C --> D["calculate_costs()\nlocal cost model"]
    D -->|"CMS/HCUP-derived\nPLAN_COSTS table"| E["Priced plan tiers\n+ simplified ACA subsidy"]
    C --> F["Gemini 1.5 Flash\nget_recommendation()"]
    E --> F
    F --> G["Plain-English\nrecommendation"]
    E --> H["Cost comparison table\n(Streamlit UI)"]
```

- **Extraction** (`extract_fields`, [app.py:49](app.py#L49)) — Gemini parses free text into structured fields, returned as strict JSON.
- **Pricing** (`calculate_costs`, [app.py:71](app.py#L71)) — a pure, deterministic function prices four plan tiers (bronze/silver/gold/platinum) against condition-specific `annual_oop` figures sourced from CMS/HCUP averages, plus a simplified ACA premium subsidy for income under $55k. No API call, no external dependency — this is the layer a hiring manager can unit test.
- **Recommendation** (`get_recommendation`, [app.py:104](app.py#L104)) — a second Gemini call turns the priced options into a warm, specific recommendation.

## Technical highlights

- Two-stage LLM pipeline (extract → recommend) with a deterministic pricing layer sandwiched in between, so the one part of the system that must be correct (cost math) never depends on model output.
- Structured-output prompting (strict JSON contract) with defensive parsing (markdown-fence stripping before `json.loads`).
- **Privacy note:** the user's free-text description — which can include age, income, state, and health conditions — is sent to Google's Gemini API twice, with no server-side storage, logging, or persistence beyond the Streamlit session. There is currently no on-screen consent notice about this third-party transmission; treat this as a proof-of-concept, not a HIPAA-appropriate intake flow.
- No hardcoded secrets — the API key is read from `GEMINI_API_KEY` (env var or `st.secrets`) and the app fails fast with an explicit error if it's missing.

## Run it locally

```bash
pip install -r requirements.txt
export GEMINI_API_KEY="your-key-here"   # or add it to .streamlit/secrets.toml
streamlit run app.py
```

Get a Gemini API key at [aistudio.google.com/apikey](https://aistudio.google.com/apikey).

## Stack

Streamlit · Google Gemini 1.5 Flash · pandas

---
Proof of concept — always consult a licensed insurance advisor before making a coverage decision.

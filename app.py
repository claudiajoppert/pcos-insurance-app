"""Chronic Condition Insurance Guide.

A single-page Streamlit app that turns a free-text description of someone's
health situation into a ranked, cost-estimated insurance plan recommendation.
Pipeline: Gemini extracts structured fields from free text -> a local cost
model prices CMS/HCUP-derived plan tiers against those fields -> Gemini turns
the priced options into a plain-English recommendation.
"""

import os

import streamlit as st
import google.generativeai as genai
import pandas as pd
import json

# ── CONFIG ───────────────────────────────────────────────────────────────────
# Never hardcode API keys. Set GEMINI_API_KEY via environment variable, or
# via .streamlit/secrets.toml (st.secrets) when deploying to Streamlit Cloud.
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY") or st.secrets.get("GEMINI_API_KEY", None)
if not GEMINI_API_KEY:
    st.error(
        "Missing GEMINI_API_KEY. Set it as an environment variable "
        "(`export GEMINI_API_KEY=...`) or add it to `.streamlit/secrets.toml` "
        "before running this app."
    )
    st.stop()

genai.configure(api_key=GEMINI_API_KEY)
model = genai.GenerativeModel("gemini-1.5-flash")

# ── COST DATA ─────────────────────────────────────────────────────────────────
# Based on CMS and HCUP published averages for metabolic conditions
PLAN_COSTS = {
    "bronze": {
        "premium_monthly": 350,
        "deductible": 7000,
        "out_of_pocket_max": 9100,
        "annual_oop": {"diabetes": 5800, "prediabetes": 2100, "pcos": 3200},
        "glp1_covered": False,
        "specialist_covered": False
    },
    "silver": {
        "premium_monthly": 520,
        "deductible": 3500,
        "out_of_pocket_max": 7000,
        "annual_oop": {"diabetes": 3900, "prediabetes": 1400, "pcos": 2100},
        "glp1_covered": True,
        "specialist_covered": True
    },
    "gold": {
        "premium_monthly": 720,
        "deductible": 1000,
        "out_of_pocket_max": 4000,
        "annual_oop": {"diabetes": 2200, "prediabetes": 800, "pcos": 1400},
        "glp1_covered": True,
        "specialist_covered": True
    },
    "platinum": {
        "premium_monthly": 950,
        "deductible": 0,
        "out_of_pocket_max": 2000,
        "annual_oop": {"diabetes": 1200, "prediabetes": 500, "pcos": 900},
        "glp1_covered": True,
        "specialist_covered": True
    }
}

# ── STEP 1: EXTRACT FIELDS ────────────────────────────────────────────────────
def extract_fields(user_input: str) -> dict:
    """Use Gemini to pull structured fields (conditions, age, state, income,
    GLP-1 use, specialist need) out of a free-text health/financial description.
    Raises json.JSONDecodeError if the model doesn't return valid JSON.
    """
    prompt = f"""
You are a healthcare data analyst. Extract structured info from this description.
Return ONLY valid JSON, no extra text, no markdown, no backticks.

{{
  "conditions": ["list from: pcos, diabetes, prediabetes"],
  "age": <integer or null>,
  "state": "<US state name or null>",
  "income_annual": <integer or null>,
  "on_glp1": <true or false>,
  "needs_specialist": <true or false>
}}

User description: {user_input}
"""
    response = model.generate_content(prompt)
    raw = response.text.strip()
    raw = raw.replace("```json", "").replace("```", "").strip()
    return json.loads(raw)

# ── STEP 2: CALCULATE COSTS ───────────────────────────────────────────────────
def calculate_costs(fields: dict) -> list[dict]:
    """Price every plan tier in PLAN_COSTS against the extracted fields, applying
    a simplified ACA premium subsidy for incomes under $55k. Pure function, no
    API calls — deterministic and unit-testable.
    """
    conditions = fields.get("conditions", ["pcos"])
    income = fields.get("income_annual") or 40000
    results = []

    for tier, data in PLAN_COSTS.items():
        annual_premium = data["premium_monthly"] * 12
        oop = 0
        for condition in conditions:
            if condition in data["annual_oop"]:
                oop = max(oop, data["annual_oop"][condition])

        total = annual_premium + oop

        # ACA subsidy estimate — very simplified
        subsidy = 0
        if income < 55000:
            subsidy = min(annual_premium * 0.4, 3000)

        results.append({
            "tier": tier.capitalize(),
            "monthly_premium": data["premium_monthly"],
            "annual_premium": annual_premium,
            "estimated_oop": oop,
            "total_annual_cost": total,
            "after_subsidy": max(0, total - subsidy),
            "glp1_covered": data["glp1_covered"],
            "specialist_covered": data["specialist_covered"]
        })

    return results

# ── STEP 3: GEMINI RECOMMENDATION ────────────────────────────────────────────
def get_recommendation(user_input: str, fields: dict, cost_results: list[dict]) -> str:
    """Send the user's raw description, extracted fields, and priced plan
    options back to Gemini for a plain-English recommendation paragraph.
    """
    cost_summary = "\n".join([
        f"- {r['tier']}: ${r['after_subsidy']:,.0f}/year total after subsidy "
        f"(${r['monthly_premium']}/mo premium, GLP-1 covered: {r['glp1_covered']})"
        for r in cost_results
    ])

    prompt = f"""
You are a compassionate healthcare data analyst helping someone with chronic conditions 
understand their insurance options. Be warm, clear, and specific. No jargon.

The person said: "{user_input}"

What we know about them:
- Conditions: {fields.get('conditions')}
- Age: {fields.get('age')}
- State: {fields.get('state')}
- Annual income: ${fields.get('income_annual'):,} if fields.get('income_annual') else 'not provided'
- Uses GLP-1 drugs (like Ozempic/retatrutide): {fields.get('on_glp1')}
- Needs specialist visits: {fields.get('needs_specialist')}

Estimated annual costs by plan tier (including premiums + out of pocket):
{cost_summary}

Write a 3-4 paragraph recommendation that:
1. Acknowledges their specific situation warmly
2. Explains which plan tier makes most sense for them and why
3. Calls out whether GLP-1 drug coverage matters for their conditions
4. Ends with one practical next step they can take today

Be honest if a more expensive plan actually saves them money long term.
"""
    response = model.generate_content(prompt)
    return response.text

# ── UI ────────────────────────────────────────────────────────────────────────
st.set_page_config(page_title="Chronic Condition Insurance Guide", page_icon="🩺")

st.title("🩺 Chronic Condition Insurance Guide")
st.markdown(
    "Tell me about your health situation in plain English. "
    "I'll help you figure out which insurance plan actually makes sense for you."
)
st.caption(
    "Built for people with PCOS, prediabetes, and Type 2 diabetes. "
    "Proof of concept — always consult a licensed insurance advisor for final decisions."
)

st.markdown("---")

example = (
    "I have PCOS and prediabetes. I'm 26, just aged off my mom's insurance, "
    "I live in California and make about $42,000 a year. "
    "My doctor mentioned I might benefit from Ozempic."
)

user_input = st.text_area(
    "Describe your situation:",
    placeholder=example,
    height=120
)

if st.button("Find my best plan →", type="primary"):
    if not user_input.strip():
        st.warning("Please describe your situation first.")
    else:
        with st.spinner("Analyzing your situation..."):

            # Step 1 — extract
            try:
                fields = extract_fields(user_input)
            except Exception as e:
                st.error(f"Could not extract your information. Try describing it differently. ({e})")
                st.stop()

            # Step 2 — calculate
            cost_results = calculate_costs(fields)

            # Step 3 — recommend
            recommendation = get_recommendation(user_input, fields, cost_results)

        # ── DISPLAY ──────────────────────────────────────────────────────────
        st.markdown("### What we understood about you")
        col1, col2, col3 = st.columns(3)
        with col1:
            st.metric("Conditions", ", ".join(fields.get("conditions", [])).upper() or "Not specified")
        with col2:
            st.metric("State", fields.get("state") or "Not specified")
        with col3:
            income = fields.get("income_annual")
            st.metric("Annual income", f"${income:,}" if income else "Not specified")

        st.markdown("---")
        st.markdown("### Estimated annual costs by plan")

        df = pd.DataFrame(cost_results)[[
            "tier", "monthly_premium", "estimated_oop",
            "after_subsidy", "glp1_covered", "specialist_covered"
        ]]
        df.columns = [
            "Plan tier", "Monthly premium ($)",
            "Est. out of pocket ($)", "Total after subsidy ($)",
            "GLP-1 covered", "Specialist covered"
        ]
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("---")
        st.markdown("### Our recommendation for you")
        st.markdown(recommendation)

        st.markdown("---")
        st.caption(
            "Cost estimates based on CMS published averages and HCUP condition-specific "
            "utilization data. Subsidy estimates use simplified ACA income thresholds. "
            "Individual costs will vary by plan and provider network."
        )

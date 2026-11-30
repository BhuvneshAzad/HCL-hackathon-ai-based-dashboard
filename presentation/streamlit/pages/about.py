"""About page: what the platform does and how it stays grounded."""
from __future__ import annotations

import streamlit as st


def render(container) -> None:
    st.title("About IT Insight AI")
    st.markdown("""
IT Insight AI compares NSE-listed Indian IT companies using **only their official annual reports**.

**How figures stay honest**
- Every metric carries company, financial year, unit, accounting basis, report and page.
- A metric is accepted only if its quoted source text is printed on the cited page and contains the value.
- Units are converted only within one currency; INR and USD are never mixed. Mismatches are shown as warnings.

**How answers stay grounded**
- Retrieval is restricted to the selected companies and years.
- Questions naming companies or entities absent from the reports are answered with
  *“Not found in the provided annual reports.”*
- The language model must cite evidence IDs; citations are rebuilt from stored metadata, and any
  statement whose figures are not printed in its cited passage is removed.
- Forecasts, price targets and investment advice are never given.
""")
    st.markdown(f"**Embeddings:** `{container.embedder_name}` · **LLM:** "
                f"`{container.llm_name if container.llm_available else 'not configured (extractive fallback)'}`")

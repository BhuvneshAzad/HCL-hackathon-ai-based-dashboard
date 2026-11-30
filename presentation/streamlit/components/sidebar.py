"""Sidebar: system status (embedder, LLM, warnings)."""
from __future__ import annotations

import streamlit as st


def render_status(embedder_name: str, llm_name: str, llm_available: bool, messages: list[str]) -> None:
    with st.sidebar:
        st.markdown("### IT Insight AI")
        st.caption("Evidence-based annual-report intelligence")
        st.markdown(f"**Embeddings:** `{embedder_name}`")
        st.markdown(f"**Answer model:** `{llm_name if llm_available else 'extractive fallback'}`")
        for message in messages:
            st.warning(message, icon="⚠️")

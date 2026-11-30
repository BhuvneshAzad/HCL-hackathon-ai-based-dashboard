"""Renders citations built by the application layer."""
from __future__ import annotations

import html

import streamlit as st

from application.dto.answer_dto import CitationDTO


def render_citations(citations: tuple[CitationDTO, ...]) -> None:
    if not citations:
        return
    with st.expander(f"Sources ({len(citations)})", expanded=True):
        for c in citations:
            printed = f" · printed p. {html.escape(c.printed_page)}" if c.printed_page else ""
            st.markdown(
                f'<div class="iti-cite"><div class="src">[{c.number}] {html.escape(c.company_name)} – '
                f'{html.escape(c.report_title)} ({html.escape(c.financial_year)}) · PDF p. {c.pdf_page}{printed}</div>'
                f'<div class="ex">{html.escape(c.excerpt)}</div></div>', unsafe_allow_html=True)

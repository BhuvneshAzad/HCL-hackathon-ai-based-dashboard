"""Report library: upload/ingest PDFs, metric extraction, page viewer, source register."""
from __future__ import annotations

import tempfile
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from application.use_cases.ingest_report import IngestRequest
from domain.exceptions.domain_exceptions import ITInsightError


def _ingest_form(container) -> None:
    companies = container.report_library.companies()
    with st.form("ingest", clear_on_submit=False):
        st.markdown("**Add an annual report (machine-readable PDF)**")
        c1, c2 = st.columns(2)
        company = c1.selectbox("Company", companies, format_func=lambda c: f"{c.name} ({c.nse_symbol})")
        fy = c2.text_input("Financial year", placeholder="FY2025-26")
        title = st.text_input("Report title", placeholder="Integrated Annual Report 2025-26")
        c3, c4 = st.columns([3, 1])
        url = c3.text_input("Official source URL (IR site / NSE / BSE)")
        downloaded = c4.date_input("Download date", value=date.today())
        upload = st.file_uploader("PDF", type=["pdf"])
        submitted = st.form_submit_button("Ingest and index", type="primary")
    if not submitted:
        return
    if upload is None or not fy.strip():
        st.error("Please provide the PDF and the financial year.")
        return
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / upload.name
        path.write_bytes(upload.getbuffer())
        with st.spinner("Extracting pages and building the search index…"):
            try:
                result = container.ingest_report.execute(IngestRequest(
                    file_path=str(path), company_id=company.company_id, title=title, financial_year=fy,
                    source_url=url, download_date=downloaded.isoformat()))
            except ITInsightError as exc:
                st.error(str(exc))
                return
    st.success(f"{result.report_id}: {result.page_count} pages, {result.chunks_indexed} chunks indexed, "
               f"printed page numbers found on {result.printed_pages_detected} pages. {result.message}")


def _metrics_panel(container, reports) -> None:
    extract = container.extract_metrics
    st.markdown("**Metric extraction** – every value is checked against the text of its cited page.")
    c1, c2 = st.columns(2)
    with c1:
        st.caption(f"Curated file: `{container.settings.curated_metrics_file}`")
        if st.button("Validate curated metrics file"):
            summary = extract.load_curated(str(container.settings.curated_metrics_file))
            st.success(f"{summary.validated} validated, {summary.failed} rejected.")
            for message in summary.messages:
                st.warning(message)
    with c2:
        usable = [r for r in reports if r.is_usable]
        report = st.selectbox("Report", usable, format_func=lambda r: r.report_id, key="llm_report")
        keys = st.multiselect("Metrics", list(extract.catalog), default=list(extract.catalog),
                              format_func=lambda k: extract.catalog[k].label)
        if st.button("Extract with Gemini", disabled=not container.llm_available or report is None):
            with st.spinner("Asking Gemini, then validating every value on its page…"):
                summary = extract.extract_with_llm(report.report_id, keys)
            st.success(f"{summary.validated} validated, {summary.failed} rejected.")
            for message in summary.messages:
                st.warning(message)
        if not container.llm_available:
            st.caption("Set GEMINI_API_KEY to enable Gemini-assisted extraction.")

    with st.expander("Find candidate pages for a metric (helps curation)"):
        usable = [r for r in reports if r.is_usable]
        if usable:
            r = st.selectbox("Report", usable, format_func=lambda x: x.report_id, key="cand_report")
            k = st.selectbox("Metric", list(extract.catalog), format_func=lambda x: extract.catalog[x].label)
            for page in extract.candidate_pages(r.report_id, k):
                st.markdown(f"**PDF p. {page.pdf_page}** (printed {page.printed_page or '—'})")
                st.text(page.text[:800])


def _page_viewer(container, reports) -> None:
    usable = [r for r in reports if r.is_usable]
    if not usable:
        return
    st.markdown("**Page viewer and search**")
    c1, c2, c3 = st.columns([2, 1, 2])
    report = c1.selectbox("Report", usable, format_func=lambda r: r.report_id, key="view_report")
    page_no = c2.number_input("PDF page", min_value=1, max_value=max(1, report.page_count), value=1)
    phrase = c3.text_input("Search phrase")
    if phrase:
        hits = container.report_library.search_pages(report.report_id, phrase)
        st.caption(f"Found on PDF pages: {', '.join(str(p.pdf_page) for p in hits) or 'none'}")
    page = container.report_library.page(report.report_id, int(page_no))
    if page:
        st.caption(f"Printed page: {page.printed_page or 'not identified'}"
                   + (" · no machine-readable text" if page.is_empty else ""))
        st.text(page.text or "(empty)")


def render(container) -> None:
    st.title("Report library")
    reports = container.report_library.list_reports()
    if reports:
        st.dataframe(pd.DataFrame([{
            "Report ID": r.report_id, "Company": r.company_id, "Title": r.title, "FY": r.financial_year,
            "Pages": r.page_count, "Empty pages": len(r.empty_pages), "Status": r.status.value,
            "Indexed": "yes" if r.indexed else "no", "Source URL": r.source_url, "Downloaded": r.download_date,
            "Note": r.status_message} for r in reports]), hide_index=True, width="stretch")
        st.download_button("Download source register (CSV)", container.report_library.source_register_csv(),
                           file_name="source_register.csv", mime="text/csv")
        if st.button("Rebuild search index for all reports"):
            with st.spinner("Re-indexing…"):
                counts = container.build_index.rebuild_all()
            st.success(", ".join(f"{k}: {v} chunks" for k, v in counts.items()))
    else:
        st.info("No reports yet. Add the official annual reports below.")

    tab_add, tab_metrics, tab_view = st.tabs(["Add report", "Metrics", "Pages"])
    with tab_add:
        _ingest_form(container)
    with tab_metrics:
        _metrics_panel(container, reports)
    with tab_view:
        _page_viewer(container, reports)

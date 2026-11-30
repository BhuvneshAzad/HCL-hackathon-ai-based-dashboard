"""Dashboard: overview + company comparison + source evidence (R1)."""
from __future__ import annotations

import html

import streamlit as st

from presentation.streamlit.components.comparison_charts import build_comparison_figure
from presentation.streamlit.components.metric_cards import comparison_table, stat_card


def render(container) -> None:
    compare = container.compare_companies
    library = container.report_library
    companies = compare.companies()
    company_ids = [c.company_id for c in companies]
    names = {c.company_id: c.name for c in companies}
    reports = library.list_reports()
    metrics = container.extract_metrics.list_metrics()

    st.title("Company comparison")
    st.caption("Every value below is extracted from an annual report and verified on its cited page. "
               "Unverified values are never charted.")

    # ---------------------------------------------------------------- overview
    cols = st.columns(4)
    with cols[0]:
        stat_card("Companies", str(len(companies)), ", ".join(names.values()))
    with cols[1]:
        usable = [r for r in reports if r.is_usable]
        stat_card("Reports processed", str(len(usable)), f"{sum(r.page_count for r in usable):,} pages")
    with cols[2]:
        stat_card("Indexed for Q&A", str(sum(1 for r in reports if r.indexed)), "reports searchable")
    with cols[3]:
        validated = sum(1 for m in metrics if m.is_validated)
        stat_card("Validated metrics", str(validated), f"{len(metrics) - validated} rejected")

    if not metrics:
        st.info("No metric records yet. Ingest the annual reports and extract metrics on the "
                "**Report Library** page (curated file or Gemini-assisted).")
        return

    # ---------------------------------------------------------------- selectors
    st.subheader("Compare")
    definitions = compare.metrics()
    with_data = {m.metric_key for m in metrics if m.is_validated}
    options = [d for d in definitions if d.key in with_data] or definitions
    c1, c2, c3 = st.columns([2, 1, 3])
    definition = c1.selectbox("Metric", options, format_func=lambda d: d.label)
    years = compare.available_years(definition.key)
    if not years:
        st.warning(f"No validated values for {definition.label.lower()} yet.")
        return
    year = c2.selectbox("Financial year", years)
    chosen = c3.multiselect("Companies", company_ids, default=company_ids, format_func=lambda c: names[c])
    if not chosen:
        st.warning("Select at least one company.")
        return

    dto = compare.execute(definition.key, tuple(chosen), year)

    for warning in dto.warnings:
        st.warning(warning, icon="⚠️")

    if dto.chart_rows:
        st.plotly_chart(build_comparison_figure(dto, company_ids), width="stretch",
                        config={"displaylogo": False})
    else:
        st.error("Nothing to chart: no validated, comparable values for this selection.")

    st.markdown("**Values and sources**")
    st.dataframe(comparison_table(dto), hide_index=True, width="stretch")

    # ---------------------------------------------------------------- source evidence
    with st.expander("Source evidence (verbatim report text)"):
        for row in dto.rows:
            label = f"{row.company_name}{' · ' + row.dimension if row.dimension else ''} – {row.source_label}"
            st.markdown(f'<div class="iti-cite"><div class="src">{html.escape(label)}</div>'
                        f'<div class="ex">“{html.escape(row.source_text)}”</div></div>', unsafe_allow_html=True)

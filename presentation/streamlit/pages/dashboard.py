"""Dashboard: overview + company comparison + source evidence (R1)."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from presentation.streamlit.components.comparison_charts import build_comparison_figure, build_year_figure
from presentation.streamlit.components.metric_cards import comparison_table, stat_card


def _year_by_year(compare, definition, chosen: list[str], years: list[str], names: dict[str, str]) -> None:
    """Same metric across every available year. Needs at least two years of data."""
    if len(years) < 2:
        return
    st.subheader("Year by year")
    company_ids = tuple(chosen)
    if definition.has_dimension:
        company_ids = (st.selectbox("Company", chosen, format_func=lambda c: names[c], key="yearly_company"),)
    dtos = [d for d in (compare.execute(definition.key, company_ids, y) for y in sorted(years)) if d.chart_rows]
    if len(dtos) < 2:
        st.info("This selection has validated values for only one year.")
        return
    if len({d.display_unit for d in dtos}) > 1:
        st.warning("These years use different units, so they are not charted together.", icon="⚠️")
        return
    for dto in dtos:
        for company_id in dto.missing_companies:
            st.warning(f"No validated {definition.label.lower()} for {names[company_id]} in "
                       f"{dto.financial_year}.", icon="⚠️")
    for company_id in company_ids:
        if len({r.basis for d in dtos for r in d.chart_rows if r.company_id == company_id}) > 1:
            st.warning(f"{names[company_id]} uses different accounting bases across these years; "
                       "they are not strictly comparable.", icon="⚠️")
    st.plotly_chart(build_year_figure(dtos), width="stretch", config={"displaylogo": False}, key="yearly_chart")
    st.caption("Each value comes from that year's own report. Later reports may restate earlier figures, and "
               "one-off costs or changed definitions can affect the comparison.")
    table = pd.concat([comparison_table(d) for d in dtos], ignore_index=True)
    table = table[table["Status"].str.contains("validated")]
    st.dataframe(table[["Company", "Segment", "FY", "Value (as disclosed)", "Basis", "Source report", "PDF page"]]
                 .sort_values(["Company", "Segment", "FY"]), hide_index=True, width="stretch")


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

    _year_by_year(compare, definition, chosen, years, names)

    # ---------------------------------------------------------------- source evidence
    with st.expander(f"Source evidence for {year} (verbatim report text)"):
        for row in dto.rows:
            label = f"{row.company_name}{' · ' + row.dimension if row.dimension else ''} – {row.source_label}"
            st.markdown(f'<div class="iti-cite"><div class="src">{html.escape(label)}</div>'
                        f'<div class="ex">“{html.escape(row.source_text)}”</div></div>', unsafe_allow_html=True)

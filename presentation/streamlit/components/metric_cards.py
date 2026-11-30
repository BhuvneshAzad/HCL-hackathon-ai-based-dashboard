"""Small KPI cards and the comparison table."""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from application.dto.comparison_dto import ComparisonDTO
from presentation.streamlit.components.comparison_charts import format_value


def stat_card(label: str, value: str, sub: str = "") -> None:
    st.markdown(f'<div class="iti-card"><div class="label">{html.escape(label)}</div>'
                f'<div class="value">{html.escape(value)}</div><div class="sub">{html.escape(sub)}</div></div>',
                unsafe_allow_html=True)


def comparison_table(dto: ComparisonDTO) -> pd.DataFrame:
    records = []
    for r in dto.rows:
        records.append({
            "Company": r.company_name,
            "Segment": r.dimension or "—",
            "Metric": r.metric_label,
            "FY": r.financial_year,
            "Value (as disclosed)": format_value(r.value, r.unit),
            f"Compared ({dto.display_unit or 'n/a'})": (format_value(r.display_value, dto.display_unit)
                                                        if r.display_value is not None else "not comparable"),
            "Basis": r.basis.replace("_", " "),
            "Source report": r.report_title,
            "PDF page": r.pdf_page,
            "Printed page": r.printed_page or "—",
            "Method": r.extraction_method.replace("_", " "),
            "Status": "✅ validated" if r.validated else "⛔ failed validation",
            "Notes": "; ".join(r.notes),
        })
    return pd.DataFrame.from_records(records)

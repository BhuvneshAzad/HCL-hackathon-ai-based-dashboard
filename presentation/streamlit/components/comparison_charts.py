"""Plotly figures built only from validated, comparable comparison rows."""
from __future__ import annotations

import plotly.graph_objects as go

from application.dto.comparison_dto import ComparisonDTO, ComparisonRowDTO
from presentation.streamlit.styles.theme import (FONT_FAMILY, GRID_COLOR, SINGLE_SERIES_COLOR, TEXT_PRIMARY,
                                                 TEXT_SECONDARY, color_for)

_HOVER = ("<b>%{x}</b><br>%{y:,.2f} {unit}<br>As disclosed: %{customdata[1]}<br>"
          "Basis: %{customdata[2]}<br>Source: %{customdata[0]}<extra></extra>")


def format_value(value: float, unit: str) -> str:
    """Readable value with unit; never rounds away disclosed precision below 2 decimals."""
    if unit == "%":
        return f"{value:,.1f}%" if round(value, 1) == value else f"{value:,.2f}%"
    text = f"{value:,.0f}" if float(value).is_integer() or abs(value) >= 1000 else f"{value:,.2f}"
    return f"{text} {unit}".strip()


def _custom(row: ComparisonRowDTO) -> list[str]:
    return [row.source_label, format_value(row.value, row.unit), row.basis.replace("_", " ")]


def _layout(fig: go.Figure, dto: ComparisonDTO, legend: bool) -> go.Figure:
    fig.update_layout(
        title=dict(text=f"{dto.metric_label} · {dto.financial_year}", font=dict(size=16, color=TEXT_PRIMARY)),
        font=dict(family=FONT_FAMILY, color=TEXT_SECONDARY, size=13),
        plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", bargap=0.45, bargroupgap=0.08, barcornerradius=4,
        margin=dict(l=10, r=10, t=56, b=10), height=420, showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="right", x=1, title=None),
        hoverlabel=dict(bgcolor="#ffffff", font=dict(color=TEXT_PRIMARY, family=FONT_FAMILY)))
    fig.update_yaxes(title=dto.display_unit, gridcolor=GRID_COLOR, zeroline=True, zerolinecolor="#c9ced4",
                     rangemode="tozero")
    fig.update_xaxes(showgrid=False, linecolor="#c9ced4")
    return fig


def build_comparison_figure(dto: ComparisonDTO, company_order: list[str] | None = None) -> go.Figure:
    """Bar chart of the comparable rows. Each bar's hover shows its report page."""
    rows = list(dto.chart_rows)
    order = company_order or sorted({r.company_id for r in rows})
    if not dto.has_dimension:
        rows.sort(key=lambda r: r.company_name)
        fig = go.Figure(go.Bar(
            x=[r.company_name for r in rows], y=[r.display_value for r in rows],
            marker=dict(color=SINGLE_SERIES_COLOR, line=dict(color="#ffffff", width=2)),
            text=[format_value(r.display_value, dto.display_unit) for r in rows], textposition="outside",
            textfont=dict(color=TEXT_PRIMARY), cliponaxis=False,
            customdata=[_custom(r) for r in rows], hovertemplate=_HOVER.replace("{unit}", dto.display_unit)))
        return _layout(fig, dto, legend=False)

    fig = go.Figure()
    for company_id in [c for c in order if any(r.company_id == c for r in rows)]:
        company_rows = [r for r in rows if r.company_id == company_id]
        fig.add_trace(go.Bar(
            name=company_rows[0].company_name, x=[r.dimension or "Total" for r in company_rows],
            y=[r.display_value for r in company_rows],
            marker=dict(color=color_for(company_id, order), line=dict(color="#ffffff", width=2)),
            customdata=[_custom(r) for r in company_rows],
            hovertemplate=_HOVER.replace("{unit}", dto.display_unit).replace("<b>%{x}</b>", "<b>%{fullData.name} · %{x}</b>")))
    fig.update_layout(barmode="group")
    return _layout(fig, dto, legend=True)

"""Plotly figures built only from validated, comparable comparison rows."""
from __future__ import annotations

import plotly.graph_objects as go

from application.dto.comparison_dto import ComparisonDTO, ComparisonRowDTO
from presentation.streamlit.styles.theme import (FONT_FAMILY, GRID_COLOR, SINGLE_SERIES_COLOR, TEXT_PRIMARY,
                                                 TEXT_SECONDARY, YEAR_RAMP, color_for, year_colors)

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
                     rangemode="tozero", automargin=True)
    fig.update_xaxes(showgrid=False, linecolor="#c9ced4", automargin=True)
    return fig


def build_year_figure(dtos: list[ComparisonDTO]) -> go.Figure:
    """One bar per year for each company, or for each segment of a single company."""
    dtos = sorted((d for d in dtos if d.chart_rows), key=lambda d: d.financial_year)[-len(YEAR_RAMP):]
    if len({d.display_unit for d in dtos}) > 1:
        raise ValueError("Years use different units and cannot share one axis.")
    segments = dtos[-1].has_dimension  # long names, so these bars are horizontal
    fig = go.Figure()
    for dto, color in zip(dtos, year_colors(len(dtos))):
        rows = sorted(dto.chart_rows, key=lambda r: (r.company_name, r.dimension or ""))
        names = [r.dimension if segments else r.company_name for r in rows]
        values = [r.display_value for r in rows]
        unit = dto.display_unit
        hover = _HOVER.replace("{unit}", unit).replace("<b>%{x}</b>", "<b>%{x} · %{fullData.name}</b>")
        if segments:
            hover = hover.replace("%{x}", "%{label}").replace("%{y:", "%{x:").replace("%{label}", "%{y}")
        fig.add_trace(go.Bar(
            name=dto.financial_year, x=values if segments else names, y=names if segments else values,
            orientation="h" if segments else "v", marker=dict(color=color, line=dict(color="#ffffff", width=2)),
            # Segment charts have too many bars to label; their values are in the tooltip and table.
            text=None if segments else [format_value(v, "%" if unit == "%" else "") for v in values],
            textposition="outside", textfont=dict(color=TEXT_PRIMARY), cliponaxis=False,
            customdata=[_custom(r) for r in rows], hovertemplate=hover))
    fig.update_layout(barmode="group")
    _layout(fig, dtos[-1], legend=True)
    if segments:
        fig.update_xaxes(title=dtos[-1].display_unit, showgrid=True, gridcolor=GRID_COLOR,
                         zeroline=True, zerolinecolor="#c9ced4")
        fig.update_yaxes(title=None, showgrid=False, zeroline=False, autorange="reversed", ticksuffix="  ")
        # Keeps every segment name visible, with room for the axis and title.
        fig.update_layout(height=max(420, 130 + 48 * len({y for trace in fig.data for y in trace.y})))
    title = f"{dtos[-1].metric_label} · {dtos[0].financial_year} to {dtos[-1].financial_year}"
    if dtos[-1].has_dimension:
        title = f"{dtos[-1].chart_rows[0].company_name} · {title}"
    return fig.update_layout(title_text=title, legend_traceorder="normal")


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

"""Metrics the dashboard can compare. Add a metric by adding one entry here."""
from __future__ import annotations

from domain.entities.financial_metric import MetricDefinition

METRIC_CATALOG: dict[str, MetricDefinition] = {d.key: d for d in (
    MetricDefinition(
        key="revenue", label="Revenue from operations", unit_kind="currency",
        keywords=("revenue from operations", "total revenue", "revenues", "income from operations"),
        description="Consolidated revenue from operations for the full financial year."),
    MetricDefinition(
        key="net_profit", label="Net profit", unit_kind="currency",
        keywords=("profit for the year", "net profit", "net income", "profit after tax"),
        description="Consolidated profit for the year attributable to shareholders."),
    MetricDefinition(
        key="operating_margin", label="Operating margin", unit_kind="percent",
        keywords=("operating margin", "ebit margin", "operating profit margin", "operating profit"),
        description="Operating (EBIT) margin as a percentage of revenue, as the company reports it."),
    MetricDefinition(
        key="employee_headcount", label="Employee headcount", unit_kind="count",
        keywords=("total employees", "headcount", "employees", "workforce", "employee strength"),
        description="Total number of employees at the end of the financial year."),
    MetricDefinition(
        key="attrition", label="Employee attrition", unit_kind="percent",
        keywords=("attrition", "voluntary attrition", "ltm attrition", "turnover rate"),
        description="Annual employee attrition rate as reported (note whether IT services / voluntary / LTM)."),
    MetricDefinition(
        key="geographic_revenue_share", label="Revenue share by geography", unit_kind="percent",
        keywords=("north america", "americas", "europe", "geography", "geographical", "rest of world", "india"),
        has_dimension=True,
        description="Share of total revenue (%) per geographic segment as disclosed."),
    MetricDefinition(
        key="vertical_revenue_share", label="Revenue share by business vertical", unit_kind="percent",
        keywords=("financial services", "bfsi", "retail", "manufacturing", "communication", "vertical", "segment"),
        has_dimension=True,
        description="Share of total revenue (%) per industry vertical / business segment as disclosed."),
)}

"""Prompt for structured metric extraction from candidate report pages."""
from __future__ import annotations

METRIC_SYSTEM_INSTRUCTION = """You extract disclosed figures from annual-report pages.
You only report values that are printed on the supplied pages. You never estimate,
compute or recall values from memory. Output JSON only."""


class MetricExtractionPromptBuilder:
    """Builds a prompt asking for one metric from a set of numbered pages."""

    system_instruction: str = METRIC_SYSTEM_INSTRUCTION

    def build(self, *, metric_label: str, metric_description: str, unit_kind: str,
              has_dimension: bool, company_name: str, financial_year: str,
              pages: list[tuple[int, str]]) -> str:
        page_blocks = "\n\n".join(f"<<PDF PAGE {num}>>\n{text}" for num, text in pages)
        dimension_rule = ("Return one item per breakdown segment, with its name in \"dimension\"."
                          if has_dimension else "Set \"dimension\" to null.")
        return f"""Company: {company_name}
Target financial year: {financial_year}
Metric: {metric_label} ({unit_kind}). {metric_description}

Find the value(s) of this metric for the target financial year on the pages below.
- "value": the number exactly as printed (keep commas/decimals, no unit).
- "unit": the unit as printed or stated in the table header (e.g. "₹ crore", "US$ million", "%", "employees").
- "financial_year": the year label as printed (e.g. "FY 2024-25", "Fiscal 2025").
- "basis": "consolidated", "standalone", "not_applicable" (for headcount/attrition) or "unknown".
- "pdf_page": the PDF page number from the <<PDF PAGE n>> marker.
- "source_text": a VERBATIM excerpt (max 300 characters) copied from that page that contains the value.
- {dimension_rule}
If the metric for the target year is not on these pages, return {{"metrics": []}}.

Return: {{"metrics": [{{"value": "", "unit": "", "financial_year": "", "basis": "", "pdf_page": 0, "source_text": "", "dimension": null}}]}}

PAGES
{page_blocks}
"""

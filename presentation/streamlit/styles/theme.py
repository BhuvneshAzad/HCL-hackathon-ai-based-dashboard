"""Visual constants. Categorical hues are validated for colour-blind separation
(dataviz reference palette); companies keep a fixed slot by registry order so a
filter never repaints them."""
from __future__ import annotations

SERIES_COLORS = ("#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17")
SINGLE_SERIES_COLOR = SERIES_COLORS[0]
# Years are ordered, so they use one hue from light (oldest) to dark (newest).
YEAR_RAMP = ("#84b9f3", "#519ced", "#2370cd", "#0f4a96")
TEXT_PRIMARY = "#1f2328"
TEXT_SECONDARY = "#5b6370"
GRID_COLOR = "#e6e8eb"
FONT_FAMILY = "Inter, system-ui, -apple-system, Segoe UI, sans-serif"

CSS = """
<style>
  .block-container {padding-top: 1.6rem; max-width: 1200px;}
  .iti-card {border: 1px solid #e6e8eb; border-radius: 10px; padding: 0.8rem 1rem; background: #fff;}
  .iti-card .label {color: #5b6370; font-size: 0.8rem; text-transform: uppercase; letter-spacing: .04em;}
  .iti-card .value {color: #1f2328; font-size: 1.6rem; font-weight: 600; line-height: 1.3;}
  .iti-card .sub {color: #5b6370; font-size: 0.8rem;}
  .iti-cite {border-left: 3px solid #257de0; padding: 0.3rem 0.7rem; margin: 0.4rem 0; background: #f6f8fa;
             border-radius: 0 6px 6px 0; font-size: 0.88rem;}
  .iti-cite .src {font-weight: 600; color: #1f2328;}
  .iti-cite .ex {color: #5b6370; white-space: pre-wrap;}
</style>
"""


def year_colors(count: int) -> list[str]:
    """``count`` (up to 4) steps spread across the ramp, light to dark."""
    if count <= 1:
        return [YEAR_RAMP[-1]]
    last = len(YEAR_RAMP) - 1
    return [YEAR_RAMP[round(i * last / (count - 1))] for i in range(count)]


def color_for(company_id: str, ordered_company_ids: list[str]) -> str:
    """Fixed colour per company based on its position in the registry."""
    index = ordered_company_ids.index(company_id) if company_id in ordered_company_ids else len(ordered_company_ids)
    return SERIES_COLORS[index % len(SERIES_COLORS)]

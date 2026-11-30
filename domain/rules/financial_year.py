"""Financial-year normalisation rules (Indian April–March fiscal years).

Canonical form: ``FY2024-25`` = year starting 1 April 2024 and ending 31 March 2025.

Documented assumption: a bare year or ``FY25`` / ``fiscal 2025`` denotes the fiscal
year *ending* in that year (the convention used by Indian IT annual reports).
"""
from __future__ import annotations

import re

from domain.exceptions.domain_exceptions import AmbiguousFinancialYearError

_RANGE = re.compile(r"(?:fy|f\.y\.|fiscal(?:\s+year)?)?\s*'?(\d{4})\s*[-–/]\s*'?(\d{2}|\d{4})\b", re.I)
_SHORT_RANGE = re.compile(r"\b(?:fy|fiscal(?:\s+year)?)\s*'?(\d{2})\s*[-–/]\s*'?(\d{2})\b", re.I)
_SHORT_FY = re.compile(r"\bfy\s*'?(\d{2})\b", re.I)
_SINGLE = re.compile(r"(?:fy|fiscal(?:\s+year)?)?\s*(\d{4})\b", re.I)


def _canonical(start_year: int) -> str:
    return f"FY{start_year}-{(start_year + 1) % 100:02d}"


def normalize_financial_year(raw: str) -> str:
    """Return the canonical ``FYyyyy-yy`` form or raise :class:`AmbiguousFinancialYearError`."""
    if raw is None or not str(raw).strip():
        raise AmbiguousFinancialYearError("Financial year is empty.")
    text = str(raw).strip()

    match = _RANGE.search(text)
    if match:
        start = int(match.group(1))
        end_raw = match.group(2)
        end = int(end_raw) if len(end_raw) == 4 else (start // 100) * 100 + int(end_raw)
        if end != start + 1:
            raise AmbiguousFinancialYearError(f"'{raw}' is not a single fiscal year.")
        return _canonical(start)

    match = _SHORT_RANGE.search(text)
    if match:
        start = 2000 + int(match.group(1))
        if int(match.group(2)) != (start + 1) % 100:
            raise AmbiguousFinancialYearError(f"'{raw}' is not a single fiscal year.")
        return _canonical(start)

    match = _SHORT_FY.search(text)
    if match:
        end = 2000 + int(match.group(1))
        return _canonical(end - 1)

    match = _SINGLE.search(text)
    if match and 1990 <= int(match.group(1)) <= 2100:
        return _canonical(int(match.group(1)) - 1)

    raise AmbiguousFinancialYearError(f"Cannot interpret financial year '{raw}'.")


def try_normalize_financial_year(raw: str) -> str | None:
    """Like :func:`normalize_financial_year` but returns ``None`` instead of raising."""
    try:
        return normalize_financial_year(raw)
    except AmbiguousFinancialYearError:
        return None

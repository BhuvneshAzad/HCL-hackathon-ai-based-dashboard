"""Unit parsing and *valid-only* conversion rules.

Conversions are allowed only between scales of the same currency
(e.g. INR crore → INR million). Currency conversion is never performed because the
platform has no trustworthy, report-disclosed exchange rate.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from domain.exceptions.domain_exceptions import IncomparableUnitsError, UnknownUnitError

SCALES: dict[str, float] = {
    "unit": 1.0, "thousand": 1e3, "lakh": 1e5, "million": 1e6, "crore": 1e7, "billion": 1e9,
}

_CURRENCY_ALIASES = {
    "INR": ("inr", "₹", "rs.", "rs", "rupees", "rupee", "`"),
    "USD": ("usd", "us$", "$", "us dollars", "dollars", "us dollar"),
}
_SCALE_ALIASES = {
    "thousand": ("thousand", "thousands", "'000", "000s"),
    "lakh": ("lakh", "lakhs", "lac"),
    "million": ("million", "millions", "mn", "mio"),
    "crore": ("crore", "crores", "cr", "cr."),
    "billion": ("billion", "billions", "bn"),
}


@dataclass(frozen=True)
class Unit:
    """A parsed unit. ``kind`` is ``currency``, ``percent`` or ``count``."""

    kind: str
    currency: str | None = None
    scale: str = "unit"

    @property
    def canonical(self) -> str:
        if self.kind == "percent":
            return "%"
        if self.kind == "count":
            return "employees" if self.currency is None else "count"
        scale = "" if self.scale == "unit" else f" {self.scale}"
        return f"{self.currency}{scale}"


def parse_unit(raw: str) -> Unit:
    """Parse a free-text unit such as ``"₹ crore"`` or ``"US$ million"``."""
    if raw is None or not str(raw).strip():
        raise UnknownUnitError("Unit is empty.")
    text = str(raw).strip().lower()
    if text in ("%", "percent", "percentage", "per cent", "pct"):
        return Unit(kind="percent")
    if text in ("employees", "employee", "headcount", "people", "persons", "number", "count", "nos", "nos."):
        return Unit(kind="count")

    currency = None
    for code, aliases in _CURRENCY_ALIASES.items():
        if any(re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", text) for a in aliases):
            currency = code
            break
    scale = "unit"
    for name, aliases in _SCALE_ALIASES.items():
        if any(re.search(rf"(?<![a-z]){re.escape(a)}(?![a-z])", text) for a in aliases):
            scale = name
            break
    if currency is None:
        raise UnknownUnitError(f"Unrecognised unit '{raw}'.")
    return Unit(kind="currency", currency=currency, scale=scale)


def convert(value: float, from_unit: Unit, to_unit: Unit) -> float:
    """Convert ``value`` between compatible units or raise :class:`IncomparableUnitsError`."""
    if from_unit.kind != to_unit.kind:
        raise IncomparableUnitsError(f"Cannot compare {from_unit.canonical} with {to_unit.canonical}.")
    if from_unit.kind != "currency":
        return value
    if from_unit.currency != to_unit.currency:
        raise IncomparableUnitsError(
            f"{from_unit.currency} and {to_unit.currency} values are not converted: "
            "no report-disclosed exchange rate is used.")
    return value * SCALES[from_unit.scale] / SCALES[to_unit.scale]

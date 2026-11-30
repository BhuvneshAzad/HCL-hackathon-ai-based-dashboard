"""Company entity."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Company:
    """An NSE-listed company covered by the platform.

    Attributes:
        company_id: Stable short identifier used everywhere (e.g. ``"TCS"``).
        name: Display name (e.g. ``"Tata Consultancy Services Limited"``).
        nse_symbol: NSE ticker symbol.
        aliases: Alternative names used to detect the company in questions.
    """

    company_id: str
    name: str
    nse_symbol: str
    aliases: tuple[str, ...] = field(default_factory=tuple)

    def all_names(self) -> tuple[str, ...]:
        """Return every name by which the company may be referred to."""
        return (self.company_id, self.name, self.nse_symbol, *self.aliases)

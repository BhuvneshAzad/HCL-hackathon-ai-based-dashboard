"""Port: registry of covered companies (kept separate from reports per ISP)."""
from __future__ import annotations

from abc import ABC, abstractmethod

from domain.entities.company import Company


class CompanyRepository(ABC):

    @abstractmethod
    def list(self) -> list[Company]: ...

    @abstractmethod
    def get(self, company_id: str) -> Company | None: ...

    @abstractmethod
    def save(self, company: Company) -> None: ...

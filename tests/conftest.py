"""Shared fixtures.

All PDFs here are SYNTHETIC and describe FICTIONAL companies (Alpha / Beta / Gamma).
Their figures are test data only and are never shown in the application.
"""
from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path
from typing import Callable

import fitz
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from config.container import build_container  # noqa: E402
from config.settings import Settings  # noqa: E402
from domain.interfaces.llm_provider import LLMProvider  # noqa: E402
from infrastructure.embeddings.sentence_transformer import HashingEmbeddingProvider  # noqa: E402

COMPANIES = [
    {"company_id": "ALPHA", "name": "Alpha Infotech", "nse_symbol": "ALPHAINF", "aliases": ["Alpha Infotech Limited", "Alpha"]},
    {"company_id": "BETA", "name": "Beta Systems", "nse_symbol": "BETASYS", "aliases": ["Beta Systems Limited", "Beta"]},
    {"company_id": "GAMMA", "name": "Gamma Digital", "nse_symbol": "GAMMADIG", "aliases": ["Gamma Digital Limited", "Gamma"]},
]

# page bodies per company; footers with printed page = pdf_page - 1 are added automatically
REPORT_PAGES = {
    "ALPHA": [
        "Alpha Infotech Limited\nIntegrated Annual Report 2024-25\n(Synthetic test fixture)",
        "Financial performance\n\nConsolidated revenue from operations for FY 2024-25 was INR 12,345 crore, "
        "a growth of 6.1% over the previous year.\n\nOperating margin stood at 24.6% for the year.",
        "Our people\n\nTotal employees at the end of the year were 1,20,500.\n\n"
        "Attrition (LTM, IT services) was 12.8% in FY 2024-25.",
        "Artificial intelligence\n\nDuring the year we launched the AlphaMind generative AI platform for clients "
        "and trained 50,000 employees in AI skills. We set up an AI centre of excellence in Pune.",
        "Revenue by geography (share of revenue)\nNorth America 52.0%\nEurope 30.0%\nIndia 8.0%\nRest of World 10.0%",
        "Risk management\n\nKey business risks include currency volatility, cybersecurity threats and "
        "client concentration in banking and financial services.",
        "",  # intentionally empty page
    ],
    "BETA": [
        "Beta Systems Limited\nAnnual Report 2024-25\n(Synthetic test fixture)",
        "Management discussion\n\nConsolidated revenue from operations for fiscal 2025 was INR 98,765 million.\n\n"
        "Operating margin for FY 2024-25 was 21.0%.",
        "Human resources\n\nOur headcount stood at 85,000 employees. Voluntary attrition was 14.2%.",
        "Digital and AI\n\nBeta launched the BetaGen AI assistant and invested in cloud and data platforms.",
        "Geographic revenue mix\nAmericas 60.0%\nEurope 25.0%\nRest of World 15.0%",
        "Risks\n\nThe principal risks are pricing pressure and talent availability.",
    ],
    "GAMMA": [
        "Gamma Digital Limited\nAnnual Report FY 2024-25\n(Synthetic test fixture)",
        "Performance overview\n\nRevenue for the year ended March 31, 2025 was US$ 3,210 million on a consolidated basis.\n\n"
        "EBIT margin was 18.5% for FY 2024-25.",
        "People\n\nTotal employees were 60,250 at year end. Attrition was 13.1% (LTM).",
        "Artificial intelligence\n\nGamma announced the GammaAI Labs initiative with 2,000 AI engineers.",
        "Revenue by geography\nNorth America 65.0%\nEurope 28.0%\nRest of World 7.0%",
        "Risk factors\n\nRisks include immigration regulation and macroeconomic slowdown.",
    ],
}


def make_pdf(path: Path, bodies: list[str], footers: bool = True) -> Path:
    doc = fitz.open()
    for index, body in enumerate(bodies, start=1):
        page = doc.new_page(width=595, height=842)
        if body:
            page.insert_textbox(fitz.Rect(50, 60, 545, 760), body, fontsize=11, fontname="helv")
            if footers and index > 1:
                page.insert_text((290, 810), str(index - 1), fontsize=9, fontname="helv")
    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(path)
    doc.close()
    return path


class FakeLLM(LLMProvider):
    """Scripted LLM: ``responder(prompt) -> str``. Records prompts for assertions."""

    def __init__(self, responder: Callable[[str], str] | None = None, available: bool = True) -> None:
        self._responder = responder or (lambda _: json.dumps({"status": "not_found", "claims": []}))
        self._available = available
        self.prompts: list[str] = []

    @property
    def name(self) -> str:
        return "fake-llm"

    def is_available(self) -> bool:
        return self._available

    def generate(self, prompt: str, *, system_instruction: str | None = None, json_output: bool = False) -> str:
        self.prompts.append(prompt)
        return self._responder(prompt)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    data = tmp_path / "data"
    (data / "financial_data").mkdir(parents=True)
    (data / "companies.json").write_text(json.dumps(COMPANIES), encoding="utf-8")
    base = Settings.from_env(env_file=str(tmp_path / "missing.env"))
    return replace(base, gemini_api_key="", embedding_provider="hashing", data_dir=data,
                   storage_dir=tmp_path / "storage", min_retrieval_score=None, chunk_size=600,
                   chunk_overlap=100, log_level="WARNING")


@pytest.fixture
def pdf_dir(tmp_path: Path) -> Path:
    folder = tmp_path / "pdfs"
    for company_id, bodies in REPORT_PAGES.items():
        make_pdf(folder / f"{company_id.lower()}_ar_2024_25.pdf", bodies)
    return folder


@pytest.fixture
def make_container(settings: Settings):
    def _make(llm: LLMProvider | None = None):
        return build_container(settings, embedder=HashingEmbeddingProvider(),
                               llm=llm or FakeLLM(available=False))
    return _make


@pytest.fixture
def ingested(make_container, pdf_dir):
    """Factory: build a container and ingest all three synthetic reports."""
    from application.use_cases.ingest_report import IngestRequest

    def _ingest(llm: LLMProvider | None = None):
        container = make_container(llm)
        titles = {"ALPHA": "Integrated Annual Report 2024-25", "BETA": "Annual Report 2024-25",
                  "GAMMA": "Annual Report FY 2024-25"}
        for company_id in REPORT_PAGES:
            container.ingest_report.execute(IngestRequest(
                file_path=str(pdf_dir / f"{company_id.lower()}_ar_2024_25.pdf"), company_id=company_id,
                title=titles[company_id], financial_year="2024-25",
                source_url="https://example.invalid/synthetic.pdf", download_date="2026-11-30"))
        return container
    return _ingest

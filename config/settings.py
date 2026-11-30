"""Application settings loaded from environment variables / ``.env``."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


def _float(name: str) -> float | None:
    value = os.getenv(name, "").strip()
    return float(value) if value else None


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str
    gemini_model: str
    llm_temperature: float
    embedding_provider: str          # "sentence_transformer" | "hashing"
    embedding_model: str
    chunk_size: int
    chunk_overlap: int
    top_k: int
    per_company_k: int
    min_retrieval_score: float | None  # None → provider-specific default
    max_empty_page_ratio: float
    extract_tables: bool
    data_dir: Path
    storage_dir: Path
    log_level: str

    @property
    def reports_dir(self) -> Path:
        return self.data_dir / "annual_reports"

    @property
    def extracted_dir(self) -> Path:
        return self.data_dir / "extracted"

    @property
    def companies_file(self) -> Path:
        return self.data_dir / "companies.json"

    @property
    def metrics_file(self) -> Path:
        return self.data_dir / "financial_data" / "metrics.json"

    @property
    def curated_metrics_file(self) -> Path:
        return self.data_dir / "financial_data" / "curated_metrics.json"

    @property
    def metadata_dir(self) -> Path:
        return self.storage_dir / "metadata"

    @property
    def index_dir(self) -> Path:
        return self.storage_dir / "vector_indexes"

    @classmethod
    def from_env(cls, env_file: str | None = None) -> "Settings":
        load_dotenv(env_file or PROJECT_ROOT / ".env")
        return cls(
            gemini_api_key=os.getenv("GEMINI_API_KEY", "").strip(),
            gemini_model=os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip(),
            llm_temperature=float(os.getenv("LLM_TEMPERATURE", "0")),
            embedding_provider=os.getenv("EMBEDDING_PROVIDER", "sentence_transformer").strip(),
            embedding_model=os.getenv("EMBEDDING_MODEL", "sentence-transformers/all-MiniLM-L6-v2").strip(),
            chunk_size=int(os.getenv("CHUNK_SIZE", "1200")),
            chunk_overlap=int(os.getenv("CHUNK_OVERLAP", "200")),
            top_k=int(os.getenv("TOP_K", "6")),
            per_company_k=int(os.getenv("PER_COMPANY_K", "4")),
            min_retrieval_score=_float("MIN_RETRIEVAL_SCORE"),
            max_empty_page_ratio=float(os.getenv("MAX_EMPTY_PAGE_RATIO", "0.5")),
            extract_tables=_bool("EXTRACT_TABLES", False),
            data_dir=Path(os.getenv("DATA_DIR", PROJECT_ROOT / "data")),
            storage_dir=Path(os.getenv("STORAGE_DIR", PROJECT_ROOT / "storage")),
            log_level=os.getenv("LOG_LEVEL", "INFO"),
        )

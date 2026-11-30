"""Text normalisation, printed-page detection and page-preserving chunking."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import replace

from domain.entities.annual_report import AnnualReport
from domain.entities.document_chunk import DocumentChunk
from domain.entities.report_page import ReportPage


class TextNormalizer:
    """Cleans PDF text without changing its meaning (numbers are never altered)."""

    _REPLACEMENTS = {" ": " ", "­": "", "ﬁ": "fi", "ﬂ": "fl",
                     "’": "'", "‘": "'", "“": '"', "”": '"', "\t": " "}

    def normalize(self, text: str) -> str:
        for old, new in self._REPLACEMENTS.items():
            text = text.replace(old, new)
        text = re.sub(r"([A-Za-z])-\n([a-z])", r"\1\2", text)  # de-hyphenate words only
        lines = [re.sub(r" {2,}", " ", line).strip() for line in text.splitlines()]
        text = "\n".join(lines)
        return re.sub(r"\n{3,}", "\n\n", text).strip()


class PrintedPageDetector:
    """Finds printed page labels in page headers/footers.

    A candidate is accepted only if its offset (``pdf_page - printed``) agrees with an
    offset that recurs across the report, so stray numbers are never mistaken for page
    labels. Pages without an accepted candidate keep ``printed_page=None``.
    """

    _PATTERNS = (re.compile(r"^(?:page\s*)?(\d{1,4})(?:\s*of\s*\d+)?$", re.I),
                 re.compile(r"^(\d{1,4})\s*[|•·]"),
                 re.compile(r"[|•·]\s*(\d{1,4})$"))

    def __init__(self, edge_lines: int = 3, min_support: int = 3) -> None:
        self._edge_lines = edge_lines
        self._min_support = min_support

    def _candidates(self, text: str) -> list[tuple[int, int]]:
        """``(printed_number, line_index)`` candidates from the first/last lines."""
        lines = text.splitlines()
        non_empty = [i for i, l in enumerate(lines) if l.strip()]
        edge_idx = list(dict.fromkeys(non_empty[: self._edge_lines] + non_empty[-self._edge_lines:]))
        found = []
        for i in edge_idx:
            for pattern in self._PATTERNS:
                match = pattern.search(lines[i].strip())
                if match:
                    found.append((int(match.group(1)), i))
                    break
        return found

    def detect(self, pages: list[ReportPage]) -> list[ReportPage]:
        per_page = {p.pdf_page: self._candidates(p.text) for p in pages}
        offsets = Counter(p - n for p, cands in per_page.items() for n in {c[0] for c in cands})
        support = max(self._min_support, int(0.1 * sum(1 for c in per_page.values() if c)))
        accepted = {o for o, count in offsets.items() if count >= support}
        result = []
        for page in pages:
            match = next(((n, i) for n, i in per_page[page.pdf_page] if page.pdf_page - n in accepted), None)
            if match is None:
                result.append(replace(page, printed_page=None))
                continue
            number, line_index = match
            lines = page.text.splitlines()
            # A bare page-number line is layout noise: drop it from the text (kept as metadata).
            if re.fullmatch(r"(?:page\s*)?\d{1,4}(?:\s*of\s*\d+)?", lines[line_index].strip(), re.I):
                lines.pop(line_index)
            result.append(replace(page, printed_page=str(number), text="\n".join(lines).strip()))
        return result


class Chunker:
    """Splits each page into overlapping chunks on paragraph/sentence boundaries.

    Chunks never cross page boundaries, so every chunk has one exact page reference.
    """

    def __init__(self, chunk_size: int = 1200, overlap: int = 200) -> None:
        if overlap >= chunk_size:
            raise ValueError("overlap must be smaller than chunk_size")
        self._size = chunk_size
        self._overlap = overlap

    def _pieces(self, text: str) -> list[str]:
        pieces: list[str] = []
        for para in re.split(r"\n\s*\n", text):
            para = para.strip()
            if not para:
                continue
            if len(para) <= self._size:
                pieces.append(para)
                continue
            for sentence in re.split(r"(?<=[.!?])\s+|\n", para):
                while len(sentence) > self._size:  # hard split very long lines (tables)
                    pieces.append(sentence[: self._size])
                    sentence = sentence[self._size - self._overlap:]
                if sentence.strip():
                    pieces.append(sentence.strip())
        return pieces

    def _tail(self, text: str) -> str:
        tail = text[-self._overlap:]
        space = tail.find(" ")
        return tail[space + 1:] if 0 <= space < len(tail) - 1 else tail

    def split_text(self, text: str) -> list[str]:
        chunks: list[str] = []
        current = ""
        for piece in self._pieces(text):
            candidate = f"{current}\n{piece}" if current else piece
            if len(candidate) <= self._size:
                current = candidate
                continue
            if current:
                chunks.append(current)
                current = f"{self._tail(current)}\n{piece}"
                if len(current) > self._size:
                    current = piece
            else:
                current = piece
        if current.strip():
            chunks.append(current)
        return chunks

    def chunk_pages(self, report: AnnualReport, pages: list[ReportPage]) -> list[DocumentChunk]:
        chunks: list[DocumentChunk] = []
        for page in pages:
            if page.is_empty:
                continue
            for index, text in enumerate(self.split_text(page.text)):
                chunks.append(DocumentChunk(
                    chunk_id=DocumentChunk.make_id(report.report_id, page.pdf_page, index),
                    report_id=report.report_id, company_id=report.company_id,
                    financial_year=report.financial_year, pdf_page=page.pdf_page,
                    printed_page=page.printed_page, text=text))
        return chunks


class DocumentProcessingService:
    """Facade used by the ingestion and indexing use cases."""

    def __init__(self, normalizer: TextNormalizer, page_detector: PrintedPageDetector,
                 chunker: Chunker) -> None:
        self._normalizer = normalizer
        self._detector = page_detector
        self._chunker = chunker

    def prepare_pages(self, raw_pages: list[ReportPage]) -> list[ReportPage]:
        """Normalise text and attach printed page labels."""
        normalised = [replace(p, text=self._normalizer.normalize(p.text)) for p in raw_pages]
        return self._detector.detect(normalised)

    def chunk(self, report: AnnualReport, pages: list[ReportPage]) -> list[DocumentChunk]:
        return self._chunker.chunk_pages(report, pages)

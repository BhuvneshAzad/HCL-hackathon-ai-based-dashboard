"""Small shared text helpers for retrieval and validation (no third-party deps)."""
from __future__ import annotations

import re

STOPWORDS = frozenset("""a about above after all also an and any are as at be been being but by can
could did do does during each for from had has have how i if in into is it its last me more most
my no not of on or our over please provide report reports same should show so some such tell than
that the their them then there these they this those through to total under up was we were what
when where which while who whom why will with would year years you your annual company companies
fy fiscal disclosed disclose give list mention mentioned describe explain summarise summarize
according per compare comparison versus vs between across selected""".split())

# Small domain thesaurus so lexical matching (and the keyword fallback) understands
# common annual-report synonyms. Each group is symmetric.
SYNONYM_GROUPS: tuple[frozenset[str], ...] = tuple(frozenset(g) for g in (
    {"headcount", "employees", "employee", "workforce", "staff", "people"},
    {"attrition", "turnover", "churn"},
    {"revenue", "revenues", "income", "turnover", "sales"},
    {"margin", "ebit", "operating"},
    {"profit", "earnings", "pat"},
    {"ai", "artificial", "intelligence", "genai", "generative"},
    {"geography", "geographic", "geographical", "region", "regions", "regional", "market", "markets"},
    {"vertical", "verticals", "industry", "industries", "segment", "segments", "domain"},
    {"risk", "risks", "threat", "threats", "challenges"},
    {"clients", "client", "customers", "customer"},
))

_TOKEN = re.compile(r"[a-z0-9]+(?:\.[0-9]+)?")
_NUMBER = re.compile(r"(?<![\w.])[-(]?\d[\d,]*(?:\.\d+)?")


def content_terms(text: str, exclude: set[str] | None = None) -> list[str]:
    """Lower-cased content words (stopwords and ``exclude`` removed), order-preserving, unique."""
    exclude = exclude or set()
    seen: list[str] = []
    for token in _TOKEN.findall(text.lower().replace(",", "")):
        if token in STOPWORDS or token in exclude or len(token) < 2:
            continue
        if token not in seen:
            seen.append(token)
    return seen


def content_phrases(text: str, exclude: set[str] | None = None) -> list[str]:
    """Adjacent content-word pairs in ``text``, e.g. ``"operating margin"``."""
    terms = set(content_terms(text, exclude))
    tokens = _TOKEN.findall(text.lower().replace(",", ""))
    return list(dict.fromkeys(f"{a} {b}" for a, b in zip(tokens, tokens[1:]) if a in terms and b in terms))


def phrase_coverage(phrases: list[str], text: str) -> float:
    """Fraction of ``phrases`` whose words appear next to each other in ``text``."""
    if not phrases:
        return 0.0
    joined = f" {' '.join(_TOKEN.findall(text.lower().replace(',', '')))} "
    return sum(1 for phrase in phrases if f" {phrase} " in joined) / len(phrases)


def synonyms(term: str) -> frozenset[str]:
    """The term plus its domain synonyms."""
    found = {term}
    for group in SYNONYM_GROUPS:
        if term in group:
            found |= group
    return frozenset(found)


def expand_query(text: str, exclude: set[str] | None = None) -> str:
    """Append domain synonyms of the question's terms (used for query embedding)."""
    extra = []
    for term in content_terms(text, exclude):
        extra.extend(sorted(synonyms(term) - {term}))
    return text if not extra else f"{text} ({' '.join(dict.fromkeys(extra))})"


def term_coverage(terms: list[str], text: str) -> float:
    """Fraction of ``terms`` found in ``text``; a synonym or a plural/prefix form counts."""
    if not terms:
        return 0.0
    tokens = set(_TOKEN.findall(text.lower().replace(",", "")))

    def present(term: str) -> bool:
        for variant in synonyms(term):
            if variant in tokens or (len(variant) >= 4 and any(tok.startswith(variant) for tok in tokens)):
                return True
        return False

    return sum(1 for t in terms if present(t)) / len(terms)


def numbers_in(text: str) -> list[str]:
    """Numbers in a text, normalised (commas and brackets removed)."""
    result = []
    for match in _NUMBER.findall(text):
        cleaned = match.replace(",", "").strip("(-")
        if cleaned and cleaned.replace(".", "").isdigit():
            result.append(cleaned.rstrip("."))
    return result


_YEARLIKE = re.compile(r"^(19|20)\d{2}$")


def is_year_like(number: str) -> bool:
    return bool(_YEARLIKE.match(number))

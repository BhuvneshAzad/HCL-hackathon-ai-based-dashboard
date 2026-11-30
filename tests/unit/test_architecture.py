"""Enforces the Clean Architecture dependency rules by scanning imports."""
import ast
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

FORBIDDEN = {
    "domain": {"application", "infrastructure", "presentation", "config", "streamlit", "google", "faiss",
               "fitz", "pymupdf", "numpy", "sentence_transformers", "plotly", "pandas"},
    "application": {"infrastructure", "presentation", "config", "streamlit", "google", "faiss", "fitz",
                    "pymupdf", "sentence_transformers", "plotly"},
    "infrastructure": {"application", "presentation", "streamlit"},
    "presentation": {"infrastructure", "google", "faiss", "fitz", "pymupdf", "sentence_transformers"},
}


def _imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.parametrize("layer", sorted(FORBIDDEN))
def test_layer_dependencies(layer):
    violations = []
    for file in (ROOT / layer).rglob("*.py"):
        bad = _imports(file) & FORBIDDEN[layer]
        if bad:
            violations.append(f"{file.relative_to(ROOT)} imports {sorted(bad)}")
    assert not violations, "\n".join(violations)


def test_presentation_never_calls_llm_directly():
    for file in (ROOT / "presentation").rglob("*.py"):
        text = file.read_text(encoding="utf-8")
        assert "generate_content" not in text and "GeminiProvider" not in text, file

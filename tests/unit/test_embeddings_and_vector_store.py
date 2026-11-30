"""Embedding provider contract and FAISS vector-store operations."""
import math

import pytest

from domain.entities.document_chunk import DocumentChunk
from domain.exceptions.domain_exceptions import VectorStoreError
from domain.interfaces.embedding_provider import EmbeddingProvider
from domain.interfaces.vector_store import SearchFilter, VectorStore
from infrastructure.embeddings.sentence_transformer import HashingEmbeddingProvider
from infrastructure.vector_store.faiss_store import FAISSVectorStore


def _chunk(cid, company, text, fy="FY2024-25", page=1):
    return DocumentChunk(cid, f"{company}_{fy}", company, fy, page, None, text)


@pytest.fixture
def embedder():
    return HashingEmbeddingProvider(dimension=256)


def test_hashing_embedder_contract(embedder):
    assert isinstance(embedder, EmbeddingProvider)
    vec = embedder.embed_query("Revenue from operations 2,40,893 crore")
    assert len(vec) == embedder.dimension
    assert math.isclose(sum(v * v for v in vec), 1.0, rel_tol=1e-6)
    assert vec == embedder.embed_documents(["Revenue from operations 2,40,893 crore"])[0]  # deterministic


def test_faiss_search_filter_and_remove(tmp_path, embedder):
    store = FAISSVectorStore(str(tmp_path), embedder.name, embedder.dimension)
    assert isinstance(store, VectorStore)
    chunks = [_chunk("a1", "A", "attrition was 12 percent"), _chunk("b1", "B", "attrition was 14 percent"),
              _chunk("a2", "A", "revenue grew strongly", fy="FY2023-24")]
    store.add(chunks, embedder.embed_documents([c.text for c in chunks]))
    query = embedder.embed_query("attrition")

    results = store.search(query, 5)
    assert results[0].chunk.chunk_id in ("a1", "b1")
    assert [r.score for r in results] == sorted((r.score for r in results), reverse=True)

    only_b = store.search(query, 5, SearchFilter(company_ids=("B",)))
    assert [r.chunk.chunk_id for r in only_b] == ["b1"]
    fy = store.search(query, 5, SearchFilter(financial_years=("FY2023-24",)))
    assert [r.chunk.chunk_id for r in fy] == ["a2"]

    assert store.remove_report("A_FY2024-25") == 1
    assert store.count() == 2 and store.get_chunk("a1") is None
    assert store.search(query, 1)[0].chunk.chunk_id == "b1"


def test_faiss_persistence_and_embedder_mismatch(tmp_path, embedder):
    store = FAISSVectorStore(str(tmp_path), embedder.name, embedder.dimension)
    store.add([_chunk("a1", "A", "text")], embedder.embed_documents(["text"]))
    store.save()
    reloaded = FAISSVectorStore(str(tmp_path), embedder.name, embedder.dimension)
    assert reloaded.count() == 1 and reloaded.get_chunk("a1").text == "text"

    other = HashingEmbeddingProvider(dimension=128)
    mismatched = FAISSVectorStore(str(tmp_path), other.name, other.dimension)
    assert mismatched.count() == 0 and "Rebuild" in mismatched.load_warning


def test_faiss_rejects_duplicates_and_bad_vectors(tmp_path, embedder):
    store = FAISSVectorStore(str(tmp_path), embedder.name, embedder.dimension)
    store.add([_chunk("a1", "A", "x")], [embedder.embed_query("x")])
    with pytest.raises(VectorStoreError):
        store.add([_chunk("a1", "A", "x")], [embedder.embed_query("x")])
    with pytest.raises(VectorStoreError):
        store.add([_chunk("a2", "A", "x")], [[0.1, 0.2]])
    with pytest.raises(VectorStoreError):
        store.add([_chunk("a3", "A", "x")], [])

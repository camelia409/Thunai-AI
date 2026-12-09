"""Persistent semantic MemoryStore (owner: Abi): ChromaDB + local Ollama embeddings.

- Implements the MemoryStore protocol (core/contracts/interfaces.py) unchanged.
- Patient isolation is enforced HERE: every query carries where={"patient_id": ...};
  the patient_id comes from the authenticated CallerContext via the conversation service.
- Embeddings are computed explicitly with Ollama `nomic-embed-text` (local, loopback);
  Chroma's default embedding function is never used, so no model is downloaded.
- Chroma telemetry is disabled: no external network traffic.
- Failures never fabricate memories: a failed add stores nothing, a failed search
  returns []. Consent is checked by the caller before any call reaches this class.
"""
from __future__ import annotations

import logging
from datetime import datetime
from typing import Callable, Protocol

import httpx

from app.core.contracts.schemas import MemoryRecord

log = logging.getLogger("thunai.memory")


class Embedder(Protocol):
    name: str

    def embed(self, texts: list[str], *, query: bool) -> list[list[float]]: ...


class OllamaEmbedder:
    """nomic-embed-text via Ollama /api/embed. Uses nomic's task prefixes."""

    def __init__(self, base_url: str = "http://127.0.0.1:11434", model: str = "nomic-embed-text",
                 timeout_s: float = 10.0, transport: httpx.BaseTransport | None = None):
        self.base_url, self.model, self.transport = base_url.rstrip("/"), model, transport
        self.timeout = httpx.Timeout(timeout_s, connect=3.0)
        self.name = f"ollama:{model}"

    def embed(self, texts: list[str], *, query: bool) -> list[list[float]]:
        prefix = "search_query: " if query else "search_document: "
        with httpx.Client(timeout=self.timeout, transport=self.transport) as client:  # always closed
            r = client.post(f"{self.base_url}/api/embed",
                            json={"model": self.model, "input": [prefix + t for t in texts]})
            r.raise_for_status()
            vectors = r.json()["embeddings"]
        if len(vectors) != len(texts) or not all(vectors):
            raise ValueError("embedding count mismatch")
        return vectors


class ChromaMemoryStore:
    def __init__(self, path: str, embedder: Embedder, *, collection: str = "thunai_memory",
                 max_distance: float = 0.33, client_factory: Callable | None = None):
        import chromadb
        from chromadb.config import Settings as ChromaSettings

        self.embedder, self.max_distance = embedder, max_distance
        self.client = (client_factory or chromadb.PersistentClient)(
            path=path, settings=ChromaSettings(anonymized_telemetry=False, allow_reset=False))
        self.col = self.client.get_or_create_collection(
            collection, metadata={"hnsw:space": "cosine"}, embedding_function=None)

    # ---- MemoryStore protocol ----
    def add(self, record: MemoryRecord) -> None:
        try:
            [vector] = self.embedder.embed([record.text], query=False)
            self.col.upsert(ids=[record.id], embeddings=[vector], documents=[record.text], metadatas=[{
                "patient_id": record.patient_id, "kind": record.kind, "language": record.language.value,
                "source_turn_id": record.source_turn_id or "", "created_at": record.created_at.isoformat(),
                "embed_model": self.embedder.name}])
        except Exception as exc:  # noqa: BLE001 - never crash the turn; nothing is stored
            log.warning("memory add failed type=%s (nothing stored)", type(exc).__name__)

    def search(self, patient_id: str, query: str, k: int = 5) -> list[MemoryRecord]:
        if not patient_id or not query.strip():
            return []
        try:
            [vector] = self.embedder.embed([query], query=True)
            res = self.col.query(query_embeddings=[vector], n_results=max(1, k),
                                 where={"patient_id": patient_id},  # isolation inside the adapter
                                 include=["documents", "metadatas", "distances"])
        except Exception as exc:  # noqa: BLE001 - degrade to "no memory", never fabricate
            log.warning("memory search failed type=%s (no memories used)", type(exc).__name__)
            return []
        out: list[MemoryRecord] = []
        for mid, doc, meta, dist in zip(res["ids"][0], res["documents"][0], res["metadatas"][0],
                                        res["distances"][0]):
            if meta.get("patient_id") != patient_id or dist > self.max_distance:
                continue  # defence in depth + relevance threshold (unrelated memories excluded)
            out.append(MemoryRecord(id=mid, patient_id=patient_id, kind=meta["kind"], text=doc,
                                    language=meta["language"], source_turn_id=meta.get("source_turn_id") or None,
                                    created_at=datetime.fromisoformat(meta["created_at"]), expires_at=None))
        return out

    def delete_patient(self, patient_id: str) -> int:
        """A05-D: delete every record of ONE patient. Failures RAISE (never a silent 0) so the
        caller can report an explicit error instead of a false success."""
        try:
            ids = self.col.get(where={"patient_id": patient_id}, include=[])["ids"]
            if ids:
                self.col.delete(ids=ids)
            return len(ids)
        except Exception as exc:
            log.warning("memory delete failed type=%s", type(exc).__name__)
            raise

    def count_patient(self, patient_id: str) -> int:
        """Records stored for one patient; raises if the store cannot be read."""
        return len(self.col.get(where={"patient_id": patient_id}, include=[])["ids"])


def build_memory_store(settings):
    """MEMORY_BACKEND=memory (default, offline) | chroma (persistent, local Ollama embeddings)."""
    from app.core.config import ROOT
    from app.core.storage.memory import InMemoryMemoryStore

    if settings.memory_backend != "chroma":
        return InMemoryMemoryStore()
    from pathlib import Path
    path = Path(settings.chroma_dir)
    path = path if path.is_absolute() else ROOT / path
    path.mkdir(parents=True, exist_ok=True)
    return ChromaMemoryStore(str(path), OllamaEmbedder(settings.ollama_base_url, settings.embed_model),
                             max_distance=settings.memory_max_distance)

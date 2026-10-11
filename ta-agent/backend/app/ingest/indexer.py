"""
Indexer — stores chunks in SQLite and ChromaDB per R6, V6.

Architecture (from spec):
  SQLite = source of truth for all structured data including chunk full text
  ChromaDB = searchable index only; stores embedding + chunk_id + metadata
             (doc_id, doc_type, section). The chunk_id links back to SQLite.

ChromaDB collection: one per project, named project_<id>.
Embedding model: nvidia/nemotron-3-embed-1b via direct httpx POST.
No local fallback — NVIDIA embedding is mandatory per spec A.2.

Notes on retrieval strategy:
  nemotron-3-embed-1b produces coarse semantic distances on short requirement
  chunks (~100–400 chars). Cosine distances cluster tightly (0.41–1.20 range).
  For small corpora (< 50 chunks) we retrieve ALL chunks and let the LLM do
  relevance filtering. For larger corpora we use semantic search + force-include
  directly-cited chunk IDs so the LLM always sees the source-of-truth text.
"""

import logging
import os

logger = logging.getLogger(__name__)

# ── Telemetry silence ─────────────────────────────────────────────────────────
# Chroma 0.5.23 has a capture() arity bug that logs "Failed to send telemetry
# event …" on every call even when telemetry is disabled. Silence at log level.
os.environ.setdefault("ANONYMIZED_TELEMETRY", "False")
logging.getLogger("chromadb.telemetry").setLevel(logging.CRITICAL)
logging.getLogger("chromadb.telemetry.product.posthog").setLevel(logging.CRITICAL)
logging.getLogger("posthog").setLevel(logging.CRITICAL)

# ── Chroma client singleton ───────────────────────────────────────────────────
# PersistentClient uses a shared-system cache keyed by path+settings.
# Re-creating with different settings raises "already exists with different
# settings". Keep one client per chroma_path for the lifetime of the process.
_chroma_clients: dict[str, object] = {}


def _get_chroma_client(path: str):
    """Return (or create) the process-level singleton PersistentClient."""
    if path not in _chroma_clients:
        import chromadb
        import chromadb.config
        s = chromadb.config.Settings(anonymized_telemetry=False)
        _chroma_clients[path] = chromadb.PersistentClient(path=path, settings=s)
    return _chroma_clients[path]


# ── Embedding function ────────────────────────────────────────────────────────
class _NvidiaEmbeddingFunction:
    """
    ChromaDB EmbeddingFunction backed by NVIDIA's /embeddings endpoint.

    Calls the endpoint directly via httpx — bypasses Chroma's OpenAIEmbeddingFunction
    which has a Chroma 0.5.23 bug that re-raises openai errors as TypeError.

    Returns list[list[float]] — ChromaDB's expected protocol.
    The HNSW index internally converts to float32; no numpy conversion needed here.
    """

    def __init__(self, api_key: str, model: str, base_url: str) -> None:
        self._api_key = api_key
        self._model = model
        self._base_url = base_url.rstrip("/")

    def __call__(self, input: list[str]) -> list[list[float]]:  # noqa: A002
        import httpx
        resp = httpx.post(
            f"{self._base_url}/embeddings",
            headers={
                "Authorization": f"Bearer {self._api_key}",
                "Content-Type": "application/json",
            },
            json={"model": self._model, "input": input, "encoding_format": "float"},
            verify=False,
            timeout=60,
        )
        resp.raise_for_status()
        data = resp.json()
        # Sort by index to guarantee output order == input order
        return [item["embedding"] for item in sorted(data["data"], key=lambda x: x["index"])]


def _get_embedding_function() -> "_NvidiaEmbeddingFunction":
    """
    Return an embedding function for NVIDIA's endpoint.
    Prefers nvidia_embed_api_key; falls back to nvidia_api_key (same account).
    """
    from app.config import get_settings
    s = get_settings()
    api_key = s.nvidia_embed_api_key or s.nvidia_api_key
    if not api_key:
        raise RuntimeError(
            "No NVIDIA API key configured. Set NVIDIA_API_KEY or NVIDIA_EMBED_API_KEY in .env."
        )
    return _NvidiaEmbeddingFunction(api_key=api_key, model=s.llm_embed_model, base_url=s.llm_base_url)


# ── index_document ────────────────────────────────────────────────────────────
def index_document(db, project_id: int, doc_id: int, doc_type: str,
                   chunks: list[dict]) -> list[str]:
    """
    Store chunks in SQLite (source of truth) and ChromaDB (searchable index).

    SQLite stores: id, project_id, document_id, source_type, section, ordinal, text
    ChromaDB stores: embedding vector + metadata (doc_id, doc_type, section, chunk_id)

    Chunk IDs use a doc-global ordinal counter so IDs are unique even when
    chunk_document() is called section-by-section with per-section ordinals.

    Returns list of chunk IDs stored.
    """
    from app.db.models import Chunk
    from app.config import get_settings
    s = get_settings()
    chunk_ids: list[str] = []

    # ── SQLite: source of truth ───────────────────────────────────────────────
    # Count existing chunks for this doc so re-runs don't collide
    existing = db.query(Chunk).filter(Chunk.document_id == doc_id).count()
    global_ordinal = existing

    for chunk in chunks:
        chunk_id = f"d{doc_id}-c{global_ordinal}"
        if not db.get(Chunk, chunk_id):
            db.add(Chunk(
                id=chunk_id,
                project_id=project_id,
                document_id=doc_id,
                source_type="DOCUMENT",
                section=chunk["section"],
                ordinal=global_ordinal,
                text=chunk["text"],
            ))
        chunk_ids.append(chunk_id)
        global_ordinal += 1

    db.commit()

    # ── ChromaDB: searchable index only ───────────────────────────────────────
    # Metadata stored: doc_id, doc_type, section, chunk_id (links back to SQLite)
    try:
        chroma = _get_chroma_client(s.chroma_path)
        col = chroma.get_or_create_collection(
            f"project_{project_id}",
            embedding_function=_get_embedding_function(),
        )
        col.upsert(
            ids=chunk_ids,
            documents=[c["text"] for c in chunks],
            metadatas=[
                {
                    "doc_id":   str(doc_id),
                    "doc_type": doc_type,       # real type: SRS/BRS/HLD/LLD/OTHER
                    "section":  c["section"] or "",
                    "chunk_id": cid,            # link back to SQLite primary key
                }
                for c, cid in zip(chunks, chunk_ids)
            ],
        )
        logger.info(
            "Indexed %d chunks in ChromaDB for project %d, doc %d (%s)",
            len(chunks), project_id, doc_id, doc_type,
        )
    except Exception:
        logger.exception(
            "ChromaDB indexing failed for project %d, doc %d — "
            "chunks are in SQLite; retrieval will use SQLite fallback",
            project_id, doc_id,
        )

    return chunk_ids


# ── retrieve_chunks ───────────────────────────────────────────────────────────
def retrieve_chunks(project_id: int, query: str, n_results: int = 20,
                    include_ids: list[str] | None = None) -> list[dict]:
    """
    Retrieve semantically relevant chunks from ChromaDB for a query.

    Strategy:
    - For small corpora (≤ 30 chunks): return ALL chunks so the LLM sees
      everything (nemotron-3-embed-1b has coarse discrimination on short chunks).
    - For larger corpora: semantic search top-n + force-include `include_ids`
      (directly cited chunks) prepended so the LLM always sees source-of-truth.
    - Deduplicates by chunk_id.
    - Returns list[dict] with: chunk_id, text, doc_type, section.
    - Falls back to [] on any ChromaDB error (caller uses SQLite fallback).
    """
    from app.config import get_settings
    s = get_settings()
    try:
        chroma = _get_chroma_client(s.chroma_path)
        col = chroma.get_or_create_collection(
            f"project_{project_id}",
            embedding_function=_get_embedding_function(),
        )
        total = col.count()
        if total == 0:
            return []

        # Small corpus — return everything for best LLM context
        if total <= 30:
            raw = col.get(include=["documents", "metadatas"])
            return [
                {
                    "chunk_id": raw["ids"][i],
                    "text":     raw["documents"][i],
                    "doc_type": raw["metadatas"][i].get("doc_type", ""),
                    "section":  raw["metadatas"][i].get("section", ""),
                }
                for i in range(len(raw["ids"]))
            ]

        # Larger corpus — semantic search + force-include cited IDs
        fetch = min(n_results, total)
        qr = col.query(query_texts=[query], n_results=fetch)

        seen: set[str] = set()
        chunks: list[dict] = []
        for i, doc in enumerate(qr["documents"][0]):
            cid  = qr["ids"][0][i]
            meta = qr["metadatas"][0][i]
            dt   = meta.get("doc_type", "")
            if not dt:
                logger.warning("retrieve_chunks: empty doc_type in metadata for %s", cid)
            if cid not in seen:
                seen.add(cid)
                chunks.append({"chunk_id": cid, "text": doc,
                                "doc_type": dt, "section": meta.get("section", "")})

        # Force-include directly cited chunks (prepend so LLM sees them first)
        if include_ids:
            missing = [cid for cid in include_ids if cid not in seen]
            if missing:
                forced = col.get(ids=missing, include=["documents", "metadatas"])
                forced_chunks = []
                for i, cid in enumerate(forced.get("ids", [])):
                    if cid not in seen:
                        seen.add(cid)
                        meta = forced["metadatas"][i]
                        forced_chunks.append({
                            "chunk_id": cid,
                            "text":     forced["documents"][i],
                            "doc_type": meta.get("doc_type", ""),
                            "section":  meta.get("section", ""),
                        })
                chunks = forced_chunks + chunks   # cited chunks first

        return chunks

    except Exception:
        logger.exception("ChromaDB retrieval failed for project %d", project_id)
        return []


# ── add_user_answer_chunk ─────────────────────────────────────────────────────
def add_user_answer_chunk(db, project_id: int, question: str, answer: str,
                          clarification_id: int) -> str:
    """
    Store a clarification Q&A as a chunk (source_type=USER_ANSWER).
    Chunk ID format: ua{clarification_id}-c{ordinal}
    Returns the chunk_id.
    """
    from app.db.models import Chunk
    from app.config import get_settings
    s = get_settings()

    ordinal = db.query(Chunk).filter(
        Chunk.project_id == project_id,
        Chunk.source_type == "USER_ANSWER",
    ).count()
    chunk_id = f"ua{clarification_id}-c{ordinal}"
    text = f"Q: {question}\nA: {answer}"

    db.add(Chunk(
        id=chunk_id,
        project_id=project_id,
        document_id=None,
        source_type="USER_ANSWER",
        section="User Answer",
        ordinal=ordinal,
        text=text,
    ))
    db.commit()

    try:
        chroma = _get_chroma_client(s.chroma_path)
        col = chroma.get_or_create_collection(
            f"project_{project_id}",
            embedding_function=_get_embedding_function(),
        )
        col.upsert(
            ids=[chunk_id],
            documents=[text],
            metadatas=[{
                "doc_id":   "",
                "doc_type": "USER_ANSWER",
                "section":  "User Answer",
                "chunk_id": chunk_id,
            }],
        )
    except Exception:
        logger.exception("Failed to add USER_ANSWER chunk to ChromaDB for project %d", project_id)

    return chunk_id

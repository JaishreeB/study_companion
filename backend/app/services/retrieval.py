import httpx
import chromadb
from pathlib import Path
from rank_bm25 import BM25Okapi
from app.core.config import settings
from app.services.ingestion import chunk_text
import re



CHROMA_DIR = Path("backend/chroma_db")
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
collection = chroma_client.get_or_create_collection(name="study_chunks")


def _tokenize(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())

def _subject_where(user_id: int, subject_id: int) -> dict:
    return {
        "$and": [
            {"user_id": {"$eq": int(user_id)}},
            {"subject_id": {"$eq": int(subject_id)}},
        ]
    }


async def get_embedding(text: str) -> list[float]:
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/embeddings",
            json={"model": settings.EMBEDDING_MODEL, "prompt": text},
        )
        if response.status_code != 200:
            raise Exception(f"Ollama embedding error: {response.text}")
        return response.json().get("embedding")


async def index_document_chunks(user_id: int, subject_id: int, doc_id: int, pages_data: list[dict]):
    chunks = chunk_text(pages_data)
    if not chunks:
        return

    ids, embeddings, metadatas, documents = [], [], [], []
    for idx, chunk in enumerate(chunks):
        emb = await get_embedding(chunk["text"])
        ids.append(f"doc_{doc_id}_chunk_{idx}")
        embeddings.append(emb)
        documents.append(chunk["text"])
        metadatas.append({
            "user_id": int(user_id),
            "subject_id": int(subject_id),
            "doc_id": int(doc_id),
            "page": int(chunk["page"]),
            "chapter": str(chunk["chapter"]),
        })

    collection.add(ids=ids, embeddings=embeddings, documents=documents, metadatas=metadatas)


async def hybrid_search(user_id: int, subject_id: int, query: str, top_k: int = 4) -> list[dict]:
    where_filter = _subject_where(user_id, subject_id)
    results = collection.get(where=where_filter, include=["documents", "metadatas"])

    all_docs = results.get("documents", [])
    all_metas = results.get("metadatas", [])

    if not all_docs:
        return []

    clean_query = query.strip()
    search_query = (
        f"{clean_query} artificial intelligence definition"
        if len(clean_query.split()) <= 4
        else clean_query
    )

    query_emb = await get_embedding(search_query)
    vector_results = collection.query(
        query_embeddings=[query_emb],
        n_results=min(top_k * 2, len(all_docs)),
        where=where_filter,
        include=["documents", "metadatas", "distances"],
    )

    vector_hits = {}
    if vector_results and vector_results.get("documents"):
        docs = vector_results["documents"][0]
        metas = vector_results["metadatas"][0]
        distances = vector_results["distances"][0]
        for doc, meta, dist in zip(docs, metas, distances):
            # Lower distance = higher similarity
            score = max(0.0, 1.0 - (float(dist) / 2.0))
            vector_hits[doc] = {"text": doc, "metadata": meta, "score": score}

    tokenized_corpus = [_tokenize(doc) for doc in all_docs]
    bm25 = BM25Okapi(tokenized_corpus)
    bm25_scores = bm25.get_scores(_tokenize(search_query))
    max_bm25 = max(bm25_scores) if len(bm25_scores) > 0 and max(bm25_scores) > 0 else 1.0

    bm25_hits = {}
    for doc, meta, score in zip(all_docs, all_metas, bm25_scores):
        norm_score = float(score) / float(max_bm25)
        if norm_score > 0.05:
            bm25_hits[doc] = {"text": doc, "metadata": meta, "score": norm_score}

    combined = {}
    for doc in set(vector_hits.keys()) | set(bm25_hits.keys()):
        v_score = vector_hits[doc]["score"] if doc in vector_hits else 0.0
        b_score = bm25_hits[doc]["score"] if doc in bm25_hits else 0.0
        meta = vector_hits[doc]["metadata"] if doc in vector_hits else bm25_hits[doc]["metadata"]
        combined[doc] = {
            "text": doc,
            "metadata": meta,
            "score": max(0.0, (0.6 * v_score) + (0.4 * b_score)),
        }

    return sorted(combined.values(), key=lambda x: x["score"], reverse=True)[:top_k]
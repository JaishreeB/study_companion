import httpx
import chromadb
from pathlib import Path
from rank_bm25 import BM25Okapi
from app.core.config import settings
from app.services.ingestion import chunk_text

# Initialize local persistent ChromaDB client
CHROMA_DIR = Path("backend/chroma_db")
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
chroma_client = chromadb.PersistentClient(path=str(CHROMA_DIR))

# Get or create collection for study materials
collection = chroma_client.get_or_create_collection(name="study_chunks")

async def get_embedding(text: str) -> list[float]:
    """Generates local embeddings using Ollama."""
    async with httpx.AsyncClient(timeout=60.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/embeddings",
            json={"model": settings.EMBEDDING_MODEL, "prompt": text}
        )
        if response.status_code != 200:
            raise Exception(f"Ollama embedding error: {response.text}")
        return response.json().get("embedding")

async def index_document_chunks(user_id: int, subject_id: int, doc_id: int, pages_data: list[dict]):
    """Embeds and indexes document pages/chunks into ChromaDB."""
    chunks = chunk_text(pages_data)
    if not chunks:
        return

    ids = []
    embeddings = []
    metadatas = []
    documents = []

    for idx, chunk in enumerate(chunks):
        chunk_id = f"doc_{doc_id}_chunk_{idx}"
        text = chunk["text"]
        
        # Generate embedding via Ollama
        emb = await get_embedding(text)

        ids.append(chunk_id)
        embeddings.append(emb)
        documents.append(text)
        metadatas.append({
            "user_id": int(user_id),
            "subject_id": int(subject_id),
            "doc_id": int(doc_id),
            "page": int(chunk["page"]),
            "chapter": str(chunk["chapter"])
        })

    # Add to Chroma collection
    collection.add(
        ids=ids,
        embeddings=embeddings,
        documents=documents,
        metadatas=metadatas
    )

async def hybrid_search(user_id: int, subject_id: int, query: str, top_k: int = 4) -> list[dict]:
    """
    Performs hybrid search (Vector similarity + BM25 keyword matching) 
    filtered by user_id and subject_id.
    """
    # 1. Fetch all chunks belonging to this user and subject from ChromaDB
    results = collection.get(
        where={
            "$and": [
                {"user_id": {"$eq": int(user_id)}},
                {"subject_id": {"$eq": int(subject_id)}}
            ]
        },
        include=["documents", "metadatas"]
    )

    all_docs = results.get("documents", [])
    all_metas = results.get("metadatas", [])
    all_ids = results.get("ids", [])

    if not all_docs:
        return []

    # 2. Vector Search via ChromaDB
    query_emb = await get_embedding(query)
    vector_results = collection.query(
        query_embeddings=[query_emb],
        n_results=min(top_k * 2, len(all_docs)),
        where={
            "$and": [
                {"user_id": {"$eq": int(user_id)}},
                {"subject_id": {"$eq": int(subject_id)}}
            ]
        },
        include=["documents", "metadatas", "distances"]
    )

    vector_hits = {}
    if vector_results and vector_results.get("documents"):
        docs = vector_results["documents"][0]
        metas = vector_results["metadatas"][0]
        distances = vector_results["distances"][0]
        for doc, meta, dist in zip(docs, metas, distances):
            # FIXED: Added missing multiplication operator (*)
            score = max(0.0, 1.0 * (dist / 2.0))
            vector_hits[doc] = {"text": doc, "metadata": meta, "score": score}

    # 3. BM25 Keyword Search
    tokenized_corpus = [doc.split(" ") for doc in all_docs]
    bm25 = BM25Okapi(tokenized_corpus)
    tokenized_query = query.split(" ")
    bm25_scores = bm25.get_scores(tokenized_query)

    bm25_hits = {}
    # Normalize BM25 scores roughly between 0 and 1
    max_bm25 = max(bm25_scores) if len(bm25_scores) > 0 and max(bm25_scores) > 0 else 1.0
    for doc, meta, score in zip(all_docs, all_metas, bm25_scores):
        norm_score = float(score) / float(max_bm25)
        if norm_score > 0.05:  # threshold filter
            bm25_hits[doc] = {"text": doc, "metadata": meta, "score": norm_score}

    # 4. Combine Hybrid Scores (Alpha 0.6 vector, 0.4 keyword)
    combined_scores = {}
    all_unique_docs = set(list(vector_hits.keys()) + list(bm25_hits.keys()))

    for doc in all_unique_docs:
        v_score = vector_hits[doc]["score"] if doc in vector_hits else 0.0
        b_score = bm25_hits[doc]["score"] if doc in bm25_hits else 0.0
        
        # FIXED: Added missing multiplication operators (*) for weights
        final_score = (0.6 * v_score) + (0.4 * b_score)
        
        meta = vector_hits[doc]["metadata"] if doc in vector_hits else bm25_hits[doc]["metadata"]
        
        combined_scores[doc] = {
            "text": doc,
            "metadata": meta,
            "score": final_score
        }

    # Sort by final hybrid score descending
    sorted_results = sorted(combined_scores.values(), key=lambda x: x["score"], reverse=True)
    return sorted_results[:top_k]
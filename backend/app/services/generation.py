import httpx
import json
from app.core.config import settings
from app.services.retrieval import hybrid_search

async def ask_llm(prompt: str, temperature: float = 0.2) -> str:
    """Sends prompt to local Llama 3 via Ollama."""
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temperature
                }
            }
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")
        return response.json().get("response", "")

async def answer_student_question(user_id: int, subject_id: int, question: str, top_k: int = 4) -> dict:
    """
    RAG pipeline: Hybrid search -> Context assembly -> Strict prompt -> Citation mapping.
    """
    # 1. Retrieve top relevant chunks using hybrid search with dynamic top_k support
    hits = await hybrid_search(user_id=user_id, subject_id=subject_id, query=question, top_k=top_k)

    # 2. Check retrieval confidence / relevance threshold
    if not hits or hits[0]["score"] < 0.25:
        return {
            "answer": "Not found in your materials.",
            "sources": []
        }

    # 3. Assemble context and extract metadata sources cleanly
    context_blocks = []
    sources = []
    
    for idx, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        text = hit["text"]
        page_num = meta.get("page", 1)
        doc_id = meta.get("doc_id")
        
        context_blocks.append(f"[Source {idx}] (Page {page_num}):\n{text}")
        sources.append({
            "source_id": idx,
            "doc_id": doc_id,
            "page": page_num,
            "chapter": meta.get("chapter", f"Page {page_num}")
        })

    context_str = "\n\n".join(context_blocks)

    # 4. Construct strict system prompt adhering to hard constraints
    system_prompt = (
        "Answer only from the provided context. If the answer is not in the context, say it is not found. "
        "Always cite your sources using the [Source X] tag corresponding to the context blocks.\n\n"
        f"Context:\n{context_str}\n\n"
        f"Question: {question}\n\n"
        "Answer:"
    )

    # 5. Generate answer from Llama 3
    raw_answer = await ask_llm(system_prompt, temperature=0.2)

    # Fallback check if model claims ignorance despite context
    if not raw_answer.strip() or "not found" in raw_answer.lower():
        return {
            "answer": "Not found in your materials.",
            "sources": []
        }

    return {
        "answer": raw_answer.strip(),
        "sources": sources
    }
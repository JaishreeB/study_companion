import re
import httpx
from app.core.config import settings
from app.services.retrieval import hybrid_search


async def ask_llm(prompt: str, temperature: float = 0.2) -> str:
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": temperature,
                    "num_predict": 400,
                },
            },
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")
        return response.json().get("response", "")


async def answer_student_question(
    user_id: int,
    subject_id: int,
    question: str,
    session_history: list[dict] | None = None,
    top_k: int = 4,
) -> dict:
    hits = await hybrid_search(user_id=user_id, subject_id=subject_id, query=question, top_k=top_k)
    print("DEBUG HITS:", [(h["metadata"].get("page"), round(h["score"], 3)) for h in hits])

    if not hits or hits[0]["score"] < 0.05:
        return {"answer": "Not found in your materials.", "sources": []}

    context_blocks = []
    all_sources = []
    for idx, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        page_num = meta.get("page", 1)
        context_blocks.append(f"[Source {idx}] (Page {page_num}):\n{hit['text']}")
        all_sources.append({
            "source_id": idx,
            "doc_id": meta.get("doc_id"),
            "page": page_num,
            "chapter": meta.get("chapter", f"Page {page_num}"),
        })

    history_block = ""
    if session_history:
        recent = session_history[-4:]
        formatted = [f"Student: {m['question']}\nAssistant: {m['answer']}" for m in recent]
        history_block = "Previous Turns in This Study Session:\n" + "\n\n".join(formatted) + "\n\n"

    context_str = "\n\n".join(context_blocks)
    prompt = (
        "You are a helpful study assistant. Answer the question using the provided context blocks, "
        "combining relevant facts across sources when needed. Cite the sources you used with [Source X]. "
        "Only reply 'Not found in your materials.' if none of the context blocks contain relevant information.\n\n"
        f"{history_block}"
        f"Context:\n{context_str}\n\n"
        f"Question: {question}\n\n"
        "Answer:"
    )

    raw_answer = (await ask_llm(prompt, temperature=0.2)).strip()
    print("DEBUG RAW ANSWER:", raw_answer)

    if not raw_answer or raw_answer.lower().startswith("not found in your materials"):
        return {"answer": "Not found in your materials.", "sources": []}

    cited_ids = {
        int(n) for n in re.findall(r"\[Source\s*(\d+)\]", raw_answer, flags=re.IGNORECASE)
    }
    selected_sources = [s for s in all_sources if s["source_id"] in cited_ids]
    if not selected_sources and all_sources:
        selected_sources = [all_sources[0]]

    unique_sources = []
    seen = set()
    for src in selected_sources:
        key = (src.get("doc_id"), src.get("page"))
        if key not in seen:
            seen.add(key)
            unique_sources.append(src)

    return {"answer": raw_answer, "sources": unique_sources}
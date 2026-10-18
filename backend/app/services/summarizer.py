import httpx
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.document import Document
from app.services.retrieval import collection

async def generate_document_summary(db: Session, user_id: int, doc_id: int, mode: str = "short") -> str:
    """
    Retrieves document chunks from ChromaDB and generates a tailored summary via Ollama.
    Modes: 'short', 'detailed', 'revision'
    """
    # 1. Verify document exists and belongs to user
    doc = db.query(Document).filter(Document.id == doc_id, Document.user_id == user_id).first()
    if not doc:
        raise ValueError("Document not found")

    # 2. Fetch all stored chunks for this specific document from ChromaDB
    results = collection.get(
        where={"doc_id": int(doc_id)},
        include=["documents", "metadatas"]
    )
    
    docs = results.get("documents", [])
    if not docs:
        return "No text content found to summarize for this document."

    # Combine text up to a safe token length for Llama 3 context
    full_text = "\n\n".join(docs[:25]) # Cap chunks to avoid context overflow on CPU

    # 3. Configure prompt based on requested summary mode
    if mode == "short":
        system_prompt = (
            "You are an expert study assistant. Provide a concise, high-level summary of the following document "
            "in exactly 3 clear bullet points capturing the main takeaways.\n\n"
            f"Document Text:\n{full_text}\n\nSummary:"
        )
    elif mode == "detailed":
        system_prompt = (
            "You are an expert study assistant. Provide a comprehensive, detailed breakdown of the following document, "
            "organized by key topics and sections.\n\n"
            f"Document Text:\n{full_text}\n\nDetailed Summary:"
        )
    elif mode == "revision":
        system_prompt = (
            "You are an expert exam prep assistant. Create a high-yield revision cheat-sheet from the following document, "
            "highlighting key definitions, crucial concepts, and important formulas or rules to remember.\n\n"
            f"Document Text:\n{full_text}\n\nRevision Cheat-Sheet:"
        )
    else:
        raise ValueError("Invalid summary mode. Choose from 'short', 'detailed', or 'revision'.")

    # 4. Call Ollama LLM with extended timeout
    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(
            f"{settings.OLLAMA_BASE_URL}/api/generate",
            json={
                "model": settings.LLM_MODEL,
                "prompt": system_prompt,
                "stream": False,
                "options": {"temperature": 0.3}
            }
        )
        if response.status_code != 200:
            raise Exception(f"Ollama generation error: {response.text}")
        return response.json().get("response", "").strip()
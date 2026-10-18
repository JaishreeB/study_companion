from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List
from app.core.database import get_db
from app.models.document import Document
from app.models.subject import Subject
from app.models.user import User
from app.api.deps import get_current_user
from app.services.ingestion import save_upload_file, extract_text_per_page
from app.services.retrieval import index_document_chunks

router = APIRouter(prefix="/documents", tags=["Documents"])

class DocumentResponse(BaseModel):
    id: int
    filename: str
    doc_type: str
    pages: int
    status: str

    class Config:
        from_attributes = True

@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    subject_id: int = Form(...),
    doc_type: str = Form(...), # notes, textbook, past_paper
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    # Verify subject belongs to user
    subject = db.query(Subject).filter(Subject.id == subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")
    
    # Save file locally
    file_path = save_upload_file(file, current_user.id, subject_id)
    
    # Extract text page-by-page
    pages_data = extract_text_per_page(file_path, doc_type)
    total_pages = len(pages_data)

    # Save record to DB
    new_doc = Document(
        user_id=current_user.id,
        subject_id=subject_id,
        filename=file.filename,
        file_path=file_path,
        doc_type=doc_type,
        pages=total_pages,
        status="indexing"
    )
    db.add(new_doc)
    db.commit()
    db.refresh(new_doc)

    try:
        # Index chunks into ChromaDB using Ollama embeddings
        await index_document_chunks(current_user.id, subject_id, new_doc.id, pages_data)
        new_doc.status = "processed"
        db.commit()
    except Exception as e:
        new_doc.status = "failed"
        db.commit()
        raise HTTPException(status_code=500, detail=f"Indexing failed: {str(e)}")

    return new_doc

@router.get("/", response_model=List[DocumentResponse])
def list_documents(subject_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return db.query(Document).filter(Document.subject_id == subject_id, Document.user_id == current_user.id).all()

@router.delete("/{doc_id}")
def delete_document(doc_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found")
    
    # 1. Purge from ChromaDB
    try:
        from app.services.retrieval import collection
        collection.delete(where={"doc_id": {"$eq": int(doc_id)}})
    except Exception as e:
        print(f"ChromaDB deletion error: {e}")

    # 2. Delete file from DB
    db.delete(doc)
    db.commit()
    return {"message": "Document and associated vectors deleted successfully"}

@router.post("/{doc_id}/summarize")
async def summarize_document(doc_id: int, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    from app.services.retrieval import collection
    from app.services.study_generator import generate_llm_response

    # Retrieve all chunks belonging to this doc
    results = collection.get(where={"doc_id": {"$eq": int(doc_id)}}, include=["documents"])
    docs = results.get("documents", [])

    if not docs:
        raise HTTPException(status_code=404, detail="No chunks found for this document")

    # Select representative context (e.g. first few chunks or up to 3000 chars)
    full_context = "\n".join(docs[:6])
    prompt = f"Provide a brief, high-level summary of the following document content in 3-4 bullet points:\n\n{full_context}"
    
    summary = await generate_llm_response(prompt)
    return {"summary": summary}
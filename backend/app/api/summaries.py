from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from app.core.database import get_db
from app.models.user import User
from app.api.deps import get_current_user
from app.services.summarizer import generate_document_summary

router = APIRouter(prefix="/summaries", tags=["Summarization"])

class SummaryResponse(BaseModel):
    doc_id: int
    mode: str
    summary: str

@router.get("/{doc_id}", response_model=SummaryResponse)
async def get_document_summary(
    doc_id: int,
    mode: str = "short", # short, detailed, revision
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        summary_text = await generate_document_summary(db, current_user.id, doc_id, mode)
        return {
            "doc_id": doc_id,
            "mode": mode,
            "summary": summary_text
        }
    except ValueError as ve:
        raise HTTPException(status_code=404, detail=str(ve))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Summarization failed: {str(e)}")
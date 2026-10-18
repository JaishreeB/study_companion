from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List, Optional
import json
from app.core.database import get_db
from app.models.subject import Subject
from app.models.chat import ChatMessage
from app.models.user import User
from app.api.deps import get_current_user
from app.services.generation import answer_student_question

router = APIRouter(prefix="/chat", tags=["Chat & Q&A"])

class ChatRequest(BaseModel):
    subject_id: int
    question: str

class SourceCitation(BaseModel):
    source_id: int
    doc_id: int
    page: int
    chapter: str

class ChatResponse(BaseModel):
    answer: str
    sources: List[SourceCitation]

class FeedbackRequest(BaseModel):
    feedback: str # 'thumbs_up' or 'thumbs_down'

@router.post("/", response_model=ChatResponse)
async def chat_with_materials(
    chat_in: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    subject = db.query(Subject).filter(Subject.id == chat_in.subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    question_lower = chat_in.question.lower()
    
    # Strict overview check so normal questions stay fast and precise (top_k=4)
    overview_keywords = ["all units", "complete syllabus", "list all units", "summary of all"]
    is_overview_query = any(keyword in question_lower for keyword in overview_keywords)
    
    dynamic_top_k = 10 if is_overview_query else 4

    result = await answer_student_question(
        user_id=current_user.id,
        subject_id=chat_in.subject_id,
        question=chat_in.question,
        top_k=dynamic_top_k
    )

    chat_record = ChatMessage(
        user_id=current_user.id,
        subject_id=chat_in.subject_id,
        question=chat_in.question,
        answer=result["answer"],
        sources_json=json.dumps(result["sources"])
    )
    db.add(chat_record)
    db.commit()

    return result

@router.post("/{message_id}/feedback")
def update_feedback(
    message_id: int,
    feedback_in: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    message = db.query(ChatMessage).filter(ChatMessage.id == message_id, ChatMessage.user_id == current_user.id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Chat message not found")
    
    if feedback_in.feedback not in ["thumbs_up", "thumbs_down"]:
        raise HTTPException(status_code=400, detail="Invalid feedback type")

    message.feedback = feedback_in.feedback
    db.commit()
    return {"status": "success", "feedback": message.feedback}
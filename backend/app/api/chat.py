import datetime
import json
import uuid
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.chat import ChatMessage, StudySession
from app.models.subject import Subject
from app.models.user import User
from app.services.generation import answer_student_question

router = APIRouter(prefix="/chat", tags=["Chat & Study Sessions"])


class SessionStartRequest(BaseModel):
    subject_id: int


class SessionResponse(BaseModel):
    session_id: str
    subject_id: int
    is_active: bool


class ChatRequest(BaseModel):
    subject_id: int
    session_id: str
    question: str


class SourceCitation(BaseModel):
    source_id: int
    doc_id: int
    page: int
    chapter: str


class ChatResponse(BaseModel):
    message_id: int
    session_id: str
    answer: str
    sources: List[SourceCitation]


class ChatHistoryItem(BaseModel):
    id: int
    session_id: str
    question: str
    answer: str
    sources: List[SourceCitation]
    feedback: Optional[str] = None


class FeedbackRequest(BaseModel):
    feedback: str


def _get_or_create_session(db: Session, user_id: int, subject_id: int, session_id: str) -> StudySession:
    session_obj = (
        db.query(StudySession)
        .filter(
            StudySession.session_id == session_id,
            StudySession.user_id == user_id,
            StudySession.subject_id == subject_id,
        )
        .first()
    )
    if not session_obj:
        session_obj = StudySession(
            session_id=session_id,
            user_id=user_id,
            subject_id=subject_id,
            is_active=1,
        )
        db.add(session_obj)
        db.commit()
        db.refresh(session_obj)
    elif not session_obj.is_active:
        raise HTTPException(status_code=400, detail="This study session has ended. Start a new session.")
    return session_obj


@router.post("/sessions/start", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def start_study_session(
    req: SessionStartRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    subject = db.query(Subject).filter(Subject.id == req.subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    new_sid = str(uuid.uuid4())
    session_obj = StudySession(
        session_id=new_sid,
        user_id=current_user.id,
        subject_id=req.subject_id,
        is_active=1,
    )
    db.add(session_obj)
    db.commit()
    return {"session_id": session_obj.session_id, "subject_id": req.subject_id, "is_active": True}


@router.post("/sessions/{session_id}/end")
def end_study_session(
    session_id: str,
    clear_history: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    session_obj = (
        db.query(StudySession)
        .filter(StudySession.session_id == session_id, StudySession.user_id == current_user.id)
        .first()
    )
    if not session_obj:
        raise HTTPException(status_code=404, detail="Study session not found")

    session_obj.is_active = 0
    session_obj.ended_at = datetime.datetime.utcnow()
    if clear_history:
        db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    db.commit()
    return {"status": "ended", "session_id": session_id, "history_cleared": clear_history}


@router.get("/history", response_model=List[ChatHistoryItem])
def get_chat_history(
    subject_id: int,
    session_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.user_id == current_user.id,
            ChatMessage.subject_id == subject_id,
            ChatMessage.session_id == session_id,
        )
        .order_by(ChatMessage.id.asc())
        .all()
    )
    items = []
    for row in rows:
        try:
            sources = json.loads(row.sources_json) if row.sources_json else []
        except Exception:
            sources = []
        items.append({
            "id": row.id,
            "session_id": row.session_id,
            "question": row.question,
            "answer": row.answer,
            "sources": sources,
            "feedback": row.feedback,
        })
    return items


@router.post("/", response_model=ChatResponse)
async def chat_with_materials(
    chat_in: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    subject = db.query(Subject).filter(Subject.id == chat_in.subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    _get_or_create_session(db, current_user.id, chat_in.subject_id, chat_in.session_id)

    prior_rows = (
        db.query(ChatMessage)
        .filter(
            ChatMessage.user_id == current_user.id,
            ChatMessage.subject_id == chat_in.subject_id,
            ChatMessage.session_id == chat_in.session_id,
        )
        .order_by(ChatMessage.id.asc())
        .all()
    )
    session_history = [{"question": r.question, "answer": r.answer} for r in prior_rows]

    question_lower = chat_in.question.lower()
    overview_keywords = ["all units", "complete syllabus", "list all units", "summary of all"]
    comparison_keywords = ["difference between", "compare", "narrow ai", "agi"]

    if any(k in question_lower for k in overview_keywords):
        top_k = 10
    elif any(k in question_lower for k in comparison_keywords):
        top_k = 6
    else:
        top_k = 4

    result = await answer_student_question(
        user_id=current_user.id,
        subject_id=chat_in.subject_id,
        question=chat_in.question,
        session_history=session_history,
        top_k=top_k,
    )

    chat_record = ChatMessage(
        session_id=chat_in.session_id,
        user_id=current_user.id,
        subject_id=chat_in.subject_id,
        question=chat_in.question,
        answer=result["answer"],
        sources_json=json.dumps(result["sources"]),
    )
    db.add(chat_record)
    db.commit()
    db.refresh(chat_record)

    return {
        "message_id": chat_record.id,
        "session_id": chat_in.session_id,
        "answer": result["answer"],
        "sources": result["sources"],
    }


@router.post("/{message_id}/feedback")
def update_feedback(
    message_id: int,
    feedback_in: FeedbackRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    message = db.query(ChatMessage).filter(ChatMessage.id == message_id, ChatMessage.user_id == current_user.id).first()
    if not message:
        raise HTTPException(status_code=404, detail="Chat message not found")
    if feedback_in.feedback not in ["thumbs_up", "thumbs_down"]:
        raise HTTPException(status_code=400, detail="Invalid feedback type")

    message.feedback = feedback_in.feedback
    db.commit()
    return {"status": "success", "feedback": message.feedback}
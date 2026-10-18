from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List
import json
from app.core.database import get_db
from app.models.subject import Subject
from app.models.study_aid import Flashcard, QuizQuestion
from app.models.user import User
from app.api.deps import get_current_user
from app.services.study_generator import generate_flashcards_service, generate_single_quiz_service

router = APIRouter(prefix="/study-aids", tags=["Flashcards & Quizzes"])

class FlashcardResponse(BaseModel):
    id: int
    front: str
    back: str

    class Config:
        from_attributes = True

class QuizQuestionResponse(BaseModel):
    id: int
    question: str
    options: List[str]
    correct_answer: str

    class Config:
        from_attributes = True

@router.post("/flashcards/{subject_id}", response_model=FlashcardResponse, status_code=status.HTTP_201_CREATED)
async def create_single_flashcard(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    subject = db.query(Subject).filter(Subject.id == subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    # Generate strictly 1 flashcard to save processing time and resources
    cards_data = await generate_flashcards_service(current_user.id, subject_id, count=1)
    if not cards_data:
        raise HTTPException(status_code=400, detail="Could not generate flashcard from materials.")

    card = cards_data[0]
    front_val = card.get("front") or card.get("question") or card.get("term") or "Study Concept"
    back_val = card.get("back") or card.get("answer") or card.get("definition") or "Definition text"

    new_card = Flashcard(
        user_id=current_user.id,
        subject_id=subject_id,
        front=str(front_val),
        back=str(back_val)
    )
    db.add(new_card)
    db.commit()
    db.refresh(new_card)
    return new_card

@router.delete("/flashcards/{flashcard_id}", status_code=status.HTTP_200_OK)
def delete_flashcard(
    flashcard_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    card = db.query(Flashcard).filter(Flashcard.id == flashcard_id, Flashcard.user_id == current_user.id).first()
    if not card:
        raise HTTPException(status_code=404, detail="Flashcard not found")
    db.delete(card)
    db.commit()
    return {"message": "Flashcard deleted successfully"}

@router.get("/flashcards/{subject_id}", response_model=List[FlashcardResponse])
def get_flashcards(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    return db.query(Flashcard).filter(Flashcard.subject_id == subject_id, Flashcard.user_id == current_user.id).all()

@router.post("/quiz/{subject_id}", response_model=QuizQuestionResponse, status_code=status.HTTP_201_CREATED)
async def create_single_quiz(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    subject = db.query(Subject).filter(Subject.id == subject_id, Subject.user_id == current_user.id).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found")

    try:
        q_data = await generate_single_quiz_service(current_user.id, subject_id)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Could not generate quiz question: {str(e)}")

    if not q_data:
        raise HTTPException(status_code=400, detail="No materials found to generate quiz questions.")

    options = q_data.get("options", ["Option A", "Option B", "Option C", "Option D"])
    question_text = q_data.get("question") or "Sample Quiz Question"
    correct_val = q_data.get("correct_answer") or options[0]

    new_q = QuizQuestion(
        user_id=current_user.id,
        subject_id=subject_id,
        question=str(question_text),
        options_json=json.dumps(options),
        correct_answer=str(correct_val)
    )
    db.add(new_q)
    db.commit()
    db.refresh(new_q)
    
    return {
        "id": new_q.id,
        "question": new_q.question,
        "options": options,
        "correct_answer": new_q.correct_answer
    }

@router.get("/quiz/{subject_id}", response_model=List[QuizQuestionResponse])
def get_quiz_questions(
    subject_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    questions = db.query(QuizQuestion).filter(QuizQuestion.subject_id == subject_id, QuizQuestion.user_id == current_user.id).all()
    results = []
    for q in questions:
        try:
            options = json.loads(q.options_json)
        except Exception:
            options = []
        results.append({
            "id": q.id,
            "question": q.question,
            "options": options,
            "correct_answer": q.correct_answer
        })
    return results


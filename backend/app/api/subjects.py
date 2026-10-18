from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel
from typing import List
from app.core.database import get_db
from app.models.subject import Subject
from app.models.user import User
from app.api.deps import get_current_user

router = APIRouter(prefix="/subjects", tags=["Subjects"])

class SubjectCreate(BaseModel):
    name: str

class SubjectResponse(BaseModel):
    id: int
    name: str
    user_id: int

    class Config:
        from_attributes = True

@router.post("/", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    subject_in: SubjectCreate, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    new_subject = Subject(name=subject_in.name, user_id=current_user.id)
    db.add(new_subject)
    db.commit()
    db.refresh(new_subject)
    return new_subject

@router.get("/", response_model=List[SubjectResponse])
def list_subjects(
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    return db.query(Subject).filter(Subject.user_id == current_user.id).all()

@router.delete("/{subject_id}", status_code=status.HTTP_200_OK)
def delete_subject(
    subject_id: int, 
    db: Session = Depends(get_db), 
    current_user: User = Depends(get_current_user)
):
    """Deletes a subject belonging to the authenticated user."""
    subject = db.query(Subject).filter(
        Subject.id == subject_id, 
        Subject.user_id == current_user.id
    ).first()

    if not subject:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, 
            detail="Subject not found or unauthorized access"
        )

    db.delete(subject)
    db.commit()
    return {"message": f"Subject '{subject.name}' deleted successfully"}
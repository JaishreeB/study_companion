import datetime
from sqlalchemy import Column, Integer, String, Text, ForeignKey, DateTime
from sqlalchemy.orm import relationship
from app.core.database import Base

class ChatMessage(Base):
    __tablename__ = "chat_messages"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    subject_id = Column(Integer, ForeignKey("subjects.id"), nullable=False)
    question = Column(Text, nullable=False)
    answer = Column(Text, nullable=False)
    sources_json = Column(Text, nullable=True)  # Stored JSON of sources (doc_name, page)
    feedback = Column(String, nullable=True)     # 'thumbs_up' or 'thumbs_down'
    created_at = Column(DateTime, default=datetime.datetime.utcnow)

    owner = relationship("User")
    subject = relationship("Subject")
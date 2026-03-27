from sqlalchemy import Column, String, DateTime, Text
from datetime import datetime
from app.core.database import Base


class ProjectContext(Base):
    __tablename__ = "project_contexts"

    project_id = Column(String, primary_key=True)
    notes = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

from sqlalchemy import Column, String, DateTime, Text
from datetime import datetime
from app.core.database import Base


class Project(Base):
    __tablename__ = "projects"

    id = Column(String, primary_key=True)
    owner_email = Column(String, index=True)
    personas = Column(String)
    repo_url = Column(String, nullable=True)
    status = Column(String)
    validation_report = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

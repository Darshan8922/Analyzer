from sqlalchemy import Column, String, Integer, DateTime, Text
from datetime import datetime
from app.core.database import Base


class JobCheckpoint(Base):
    __tablename__ = "job_checkpoints"

    project_id = Column(String, primary_key=True)
    last_index = Column(Integer, default=0)
    last_agent = Column(String, nullable=True)
    state_json = Column(Text, nullable=True)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

from sqlalchemy import Column, String, Integer, Boolean, DateTime
from datetime import datetime
from app.core.database import Base


class Job(Base):
    __tablename__ = "jobs"

    id = Column(String, primary_key=True)
    project_id = Column(String, index=True)
    status = Column(String)
    progress = Column(Integer, default=0)
    paused = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)

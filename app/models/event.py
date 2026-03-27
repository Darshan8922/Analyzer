from sqlalchemy import Column, Integer, String, DateTime, Text
from datetime import datetime
from app.core.database import Base


class AgentEvent(Base):
    __tablename__ = "agent_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, index=True)
    level = Column(String, default="info")
    stage = Column(String, nullable=True)
    message = Column(String)
    payload = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)

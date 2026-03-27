from sqlalchemy import Column, String, DateTime, Text
from datetime import datetime
from app.core.database import Base


class AnalysisConfig(Base):
    __tablename__ = "analysis_configs"

    project_id = Column(String, primary_key=True)
    depth = Column(String, default="standard")
    verbosity = Column(String, default="medium")
    features_json = Column(Text, nullable=True)
    diagram_prefs_json = Column(Text, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class ConfigTemplate(Base):
    __tablename__ = "config_templates"

    id = Column(String, primary_key=True)
    owner_email = Column(String, index=True)
    name = Column(String)
    config_json = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow)

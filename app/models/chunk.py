from sqlalchemy import Column, Integer, String, Text
from app.core.database import Base


class CodeChunk(Base):
    __tablename__ = "code_chunks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, index=True)
    file_path = Column(String)
    start_line = Column(Integer)
    end_line = Column(Integer)
    chunk_type = Column(String)
    content = Column(Text)
    embedding = Column(Text, nullable=True)

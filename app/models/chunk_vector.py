from sqlalchemy import Column, Integer, String, Text
from app.core.database import Base

try:
    from pgvector.sqlalchemy import Vector
except Exception:  # pragma: no cover - optional dependency
    Vector = None


if Vector:
    class CodeChunkVector(Base):
        __tablename__ = "code_chunks_vector"

        id = Column(Integer, primary_key=True, autoincrement=True)
        project_id = Column(String, index=True)
        file_path = Column(String)
        start_line = Column(Integer)
        end_line = Column(Integer)
        chunk_type = Column(String)
        content = Column(Text)
        embedding = Column(Vector(128))
else:
    CodeChunkVector = None

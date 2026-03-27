import json
import math
import hashlib
from typing import List, Dict, Any
from app.core.database import SessionLocal, engine
from app.models.chunk import CodeChunk
from app.models.chunk_vector import CodeChunkVector


def _normalize(vec: List[float]) -> List[float]:
    norm = math.sqrt(sum(v * v for v in vec)) or 1.0
    return [v / norm for v in vec]


def simple_embed(text: str, dim: int = 128) -> List[float]:
    buckets = [0.0] * dim
    for raw in text.lower().split():
        word = "".join(ch for ch in raw if ch.isalnum())
        if not word:
            continue
        digest = hashlib.md5(word.encode("utf-8")).hexdigest()
        idx = int(digest, 16) % dim
        buckets[idx] += 1.0
    return _normalize(buckets)


def cosine_similarity(a: List[float], b: List[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    return sum(x * y for x, y in zip(a, b))


def _use_pgvector() -> bool:
    return engine.dialect.name == "postgresql" and CodeChunkVector is not None


def upsert_chunks(project_id: str, chunks: List[Dict[str, Any]]) -> None:
    db = SessionLocal()
    try:
        if _use_pgvector():
            db.query(CodeChunkVector).filter(CodeChunkVector.project_id == project_id).delete()
            for chunk in chunks:
                db.add(
                    CodeChunkVector(
                        project_id=project_id,
                        file_path=chunk["file_path"],
                        start_line=chunk["start_line"],
                        end_line=chunk["end_line"],
                        chunk_type=chunk.get("chunk_type") or "block",
                        content=chunk["content"],
                        embedding=chunk.get("embedding") or [],
                    )
                )
        else:
            db.query(CodeChunk).filter(CodeChunk.project_id == project_id).delete()
            for chunk in chunks:
                db.add(
                    CodeChunk(
                        project_id=project_id,
                        file_path=chunk["file_path"],
                        start_line=chunk["start_line"],
                        end_line=chunk["end_line"],
                        chunk_type=chunk.get("chunk_type") or "block",
                        content=chunk["content"],
                        embedding=json.dumps(chunk.get("embedding") or []),
                    )
                )
        db.commit()
    finally:
        db.close()


def search_chunks(project_id: str, query: str, top_k: int = 5) -> List[Dict[str, Any]]:
    db = SessionLocal()
    try:
        q_vec = simple_embed(query)
        if _use_pgvector():
            distance_expr = None
            try:
                distance_expr = CodeChunkVector.embedding.l2_distance(q_vec)
            except Exception:
                distance_expr = CodeChunkVector.embedding.op("<->")(q_vec)
            rows = (
                db.query(CodeChunkVector, distance_expr.label("distance"))
                .filter(CodeChunkVector.project_id == project_id)
                .order_by(distance_expr.asc())
                .limit(top_k)
                .all()
            )
            results = []
            for row, distance in rows:
                score = 1.0 / (1.0 + float(distance)) if distance is not None else 0.0
                results.append(
                    {
                        "file_path": row.file_path,
                        "start_line": row.start_line,
                        "end_line": row.end_line,
                        "chunk_type": row.chunk_type,
                        "content": row.content,
                        "score": round(score, 4),
                    }
                )
            return results

        rows = db.query(CodeChunk).filter(CodeChunk.project_id == project_id).all()
        if not rows:
            return []
        scored = []
        for row in rows:
            try:
                vec = json.loads(row.embedding) if row.embedding else []
            except Exception:
                vec = []
            score = cosine_similarity(q_vec, vec)
            scored.append((score, row))
        scored.sort(key=lambda item: item[0], reverse=True)
        results = []
        for score, row in scored[:top_k]:
            results.append(
                {
                    "file_path": row.file_path,
                    "start_line": row.start_line,
                    "end_line": row.end_line,
                    "chunk_type": row.chunk_type,
                    "content": row.content,
                    "score": round(score, 4),
                }
            )
        return results
    finally:
        db.close()

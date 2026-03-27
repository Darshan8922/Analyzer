from sqlalchemy import text
from app.core.database import Base, engine


def init_db() -> None:
    # Import models to register them with SQLAlchemy metadata
    from app.models import user, project, job  # noqa: F401
    from app.models import config, context, event, chunk, trace, llm_call, checkpoint  # noqa: F401
    if engine.dialect.name == "postgresql":
        try:
            with engine.begin() as conn:
                conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        except Exception:
            pass
        try:
            from app.models import chunk_vector  # noqa: F401
        except Exception:
            pass

    Base.metadata.create_all(bind=engine)

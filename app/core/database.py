import os
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker, declarative_base

DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./app.db")

connect_args = {}
if DATABASE_URL.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(DATABASE_URL, connect_args=connect_args)

if engine.dialect.name == "postgresql":
    try:
        from pgvector.psycopg2 import register_vector

        @event.listens_for(engine, "connect")
        def _register_vector(dbapi_connection, connection_record):
            register_vector(dbapi_connection)
    except Exception:
        pass

SessionLocal = sessionmaker(bind=engine)
Base = declarative_base()

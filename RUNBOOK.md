# Runbook

## Prerequisites
- Python 3.10+
- Optional: PostgreSQL with pgvector extension (for vector search)
- Optional: Langfuse account (for tracing)
- Optional: MCP server (for knowledge base integration)

## Setup
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Environment Variables
```powershell
# Required
$env:SECRET_KEY="change-me"

# Optional (LLM/Q&A)
$env:OPENAI_API_KEY="..."
$env:OPENAI_MODEL="gpt-4o-mini"

# Optional (GitHub ZIP import)
$env:GITHUB_TOKEN="..."

# Optional (Langfuse)
$env:LANGFUSE_PUBLIC_KEY="..."
$env:LANGFUSE_SECRET_KEY="..."
$env:LANGFUSE_HOST="https://cloud.langfuse.com"

# Optional (MCP)
$env:MCP_SERVER_URL="http://localhost:port/jsonrpc"
$env:MCP_KB_TOOL="knowledge.search"

# Optional (Postgres + pgvector)
$env:DATABASE_URL="postgresql+psycopg2://user:pass@localhost:5432/dbname"

# Optional (LLM pricing for cost tracking)
$env:LLM_PRICE_PROMPT_PER_1K="0.00015"
$env:LLM_PRICE_COMPLETION_PER_1K="0.0006"
```

## Start Backend API
```powershell
uvicorn app.main:app --reload
```

## Start Streamlit UI
```powershell
streamlit run app/ui/streamlit_app.py
```

## Open UI
- http://127.0.0.1:8501

## Notes
- If `DATABASE_URL` is Postgres, the app will create the `vector` extension automatically.
- For SSE progress updates: `GET /projects/{project_id}/events`
- For WebSocket updates: `ws://127.0.0.1:8000/projects/{project_id}/ws?token=...`

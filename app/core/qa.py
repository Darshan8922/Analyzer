import json
from typing import Dict, Any
from app.core.vector_store import search_chunks
from app.core.mcp_client import search_knowledge
from app.core.llm import call_llm
from app.core.artifacts import read_artifact
from app.workflows import orchestrator


def _load_report(project_id: str, name: str) -> dict:
    try:
        return json.loads(read_artifact(project_id, name))
    except Exception:
        return {}


def answer_question(project_id: str, question: str, persona: str | None = None) -> Dict[str, Any]:
    lower = question.lower()
    if "what are you analyzing" in lower or "current status" in lower:
        return {"answer": "Analysis status", "status": orchestrator.get_job_info(project_id)}
    if "taking so long" in lower or "slow" in lower:
        status = orchestrator.get_job_info(project_id)
        scan_report = _load_report(project_id, "scan_report.json")
        total_files = scan_report.get("total_files") or "unknown"
        return {
            "answer": f"Analysis is processing {total_files} files. Current stage: {status.get('current_stage')}.",
            "status": status,
        }

    chunks = search_chunks(project_id, question, top_k=4)
    citations = []
    for chunk in chunks:
        snippet = chunk["content"]
        if len(snippet) > 400:
            snippet = snippet[:400] + "..."
        citations.append(
            {
                "file": chunk["file_path"],
                "start_line": chunk["start_line"],
                "end_line": chunk["end_line"],
                "snippet": snippet,
                "score": chunk["score"],
            }
        )

    scan_report = _load_report(project_id, "scan_report.json")
    intel = _load_report(project_id, "repo_intelligence.json")

    kb_notes = search_knowledge(question)[:2]
    prompt = "\n".join(
        [
            f"Persona: {persona or 'SDE'}",
            f"Question: {question}",
            f"Frameworks: {', '.join(intel.get('frameworks') or [])}",
            f"Entry points: {', '.join(intel.get('entry_points') or [])}",
            f"Knowledge base notes: {', '.join(kb_notes) if kb_notes else 'none'}",
            "Relevant code snippets:",
            *(f"- {c['file']}:{c['start_line']} {c['snippet']}" for c in citations),
        ]
    )

    llm_result = call_llm(prompt, project_id=project_id, agent_name="qa")
    if llm_result.get("ok"):
        answer = llm_result.get("content") or ""
    else:
        if citations:
            paths = ", ".join({c["file"] for c in citations})
            answer = f"Found related code in {paths}. Review the snippets for details."
        else:
            answer = "No related code chunks were found. Try a more specific query."

    return {
        "question": question,
        "answer": answer,
        "citations": citations,
        "signals": {
            "frameworks": intel.get("frameworks") or [],
            "languages": scan_report.get("languages") or {},
        },
    }

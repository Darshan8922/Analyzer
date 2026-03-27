import os
import base64
import textwrap
import requests
from typing import List
from fpdf import FPDF
from app.core.paths import project_docs_dir


DOC_PRIORITY = [
    "architecture.md",
    "diagrams.md",
    "sde_documentation.md",
    "pm_documentation.md",
    "web_research.md",
]


def _collect_docs(docs_dir: str) -> List[str]:
    files = []
    for name in DOC_PRIORITY:
        path = os.path.join(docs_dir, name)
        if os.path.exists(path):
            files.append(path)
    for name in sorted(os.listdir(docs_dir)):
        path = os.path.join(docs_dir, name)
        if path.endswith(".md") and path not in files:
            files.append(path)
    return files


def _merge_markdown(paths: List[str]) -> str:
    sections = []
    for path in paths:
        try:
            with open(path, "r", encoding="utf-8") as handle:
                sections.append(handle.read().strip())
        except OSError:
            continue
    return "\n\n---\n\n".join([s for s in sections if s])


def _render_mermaid_to_png(code: str, out_path: str) -> bool:
    try:
        encoded = base64.urlsafe_b64encode(code.encode("utf-8")).decode("ascii")
        url = f"https://mermaid.ink/img/{encoded}"
        resp = requests.get(url, timeout=20)
        if not resp.ok:
            return False
        with open(out_path, "wb") as handle:
            handle.write(resp.content)
        return True
    except Exception:
        return False


def _markdown_to_pdf(markdown: str, output_path: str) -> None:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    pdf.set_font("Helvetica", size=11)

    in_mermaid = False
    mermaid_lines = []
    temp_images = []

    for raw in markdown.splitlines():
        line = raw.rstrip()
        if line.strip().startswith("```mermaid"):
            in_mermaid = True
            mermaid_lines = []
            continue
        if in_mermaid and line.strip().startswith("```"):
            in_mermaid = False
            code = "\n".join(mermaid_lines)
            image_path = output_path + f".mermaid_{len(temp_images)}.png"
            if _render_mermaid_to_png(code, image_path):
                temp_images.append(image_path)
                pdf.ln(2)
                pdf.image(image_path, w=pdf.epw)
                pdf.ln(2)
            continue
        if in_mermaid:
            mermaid_lines.append(line)
            continue
        if line.startswith("#"):
            level = line.count("#")
            title = line.strip("# ").strip()
            pdf.set_font("Helvetica", size=max(16 - level, 11))
            pdf.multi_cell(0, 8, title)
            pdf.set_font("Helvetica", size=11)
            continue
        if not line:
            pdf.ln(3)
            continue
        for wrap_line in textwrap.wrap(line, width=100):
            pdf.multi_cell(0, 5, wrap_line)

    pdf.output(output_path)
    for path in temp_images:
        try:
            os.remove(path)
        except OSError:
            pass


def export_project(project_id: str, format: str = "md") -> str:
    docs_dir = project_docs_dir(project_id)
    os.makedirs(docs_dir, exist_ok=True)
    export_dir = os.path.join(docs_dir, "exports")
    os.makedirs(export_dir, exist_ok=True)

    docs = _collect_docs(docs_dir)
    merged = _merge_markdown(docs)

    fmt = format.lower()
    if fmt == "pdf":
        output_path = os.path.join(export_dir, f"{project_id}_documentation.pdf")
        _markdown_to_pdf(merged, output_path)
        return output_path

    output_path = os.path.join(export_dir, f"{project_id}_documentation.md")
    with open(output_path, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(merged)
    return output_path

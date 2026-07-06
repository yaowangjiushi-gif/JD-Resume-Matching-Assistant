from __future__ import annotations

from io import BytesIO

from docx import Document


def build_markdown_export(match_report_markdown: str, resume_draft_markdown: str) -> str:
    return f"{match_report_markdown}\n\n---\n\n# 针对岗位的简历草稿\n\n{resume_draft_markdown.strip()}\n"


def markdown_to_docx_bytes(markdown_text: str) -> bytes:
    document = Document()
    for raw_line in markdown_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            document.add_heading(line[2:].strip(), level=1)
        elif line.startswith("## "):
            document.add_heading(line[3:].strip(), level=2)
        elif line.startswith("### "):
            document.add_heading(line[4:].strip(), level=3)
        elif line.startswith("- "):
            document.add_paragraph(line[2:].strip(), style="List Bullet")
        elif line == "---":
            document.add_page_break()
        else:
            document.add_paragraph(_strip_basic_markdown(line))

    output = BytesIO()
    document.save(output)
    return output.getvalue()


def _strip_basic_markdown(text: str) -> str:
    return text.replace("**", "").replace("__", "").strip()

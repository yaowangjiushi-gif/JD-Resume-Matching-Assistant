from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

from docx import Document
from pypdf import PdfReader


class ResumeParseError(RuntimeError):
    pass


@dataclass(frozen=True)
class ParsedResume:
    text: str
    file_type: str
    char_count: int
    preview: str
    warning: str | None = None


def parse_resume_file(file_name: str, file_bytes: bytes) -> str:
    return parse_resume_file_with_metadata(file_name, file_bytes).text


def parse_resume_file_with_metadata(file_name: str, file_bytes: bytes) -> ParsedResume:
    suffix = Path(file_name).suffix.lower()
    if suffix == ".pdf":
        text = _parse_pdf(file_bytes)
    elif suffix == ".docx":
        text = _parse_docx(file_bytes)
    else:
        raise ResumeParseError("暂只支持 PDF 和 DOCX 简历。")

    normalized = _normalize_text(text)
    if not normalized:
        raise ResumeParseError("没有从文件中提取到有效文本，请换一个文件或粘贴简历文本。")
    warning = None
    if len(normalized) < 120:
        warning = "提取到的文本较少，可能是图片型简历、复杂模板或加密文件，建议核对预览内容。"
    return ParsedResume(
        text=normalized,
        file_type=suffix.lstrip(".").upper(),
        char_count=len(normalized),
        preview=normalized[:500],
        warning=warning,
    )


def _parse_pdf(file_bytes: bytes) -> str:
    try:
        reader = PdfReader(BytesIO(file_bytes))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    except Exception as exc:
        raise ResumeParseError(f"PDF 解析失败：{exc}") from exc


def _parse_docx(file_bytes: bytes) -> str:
    try:
        document = Document(BytesIO(file_bytes))
        parts: list[str] = []
        parts.extend(paragraph.text for paragraph in document.paragraphs if paragraph.text.strip())
        for table in document.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                if cells:
                    parts.append(" | ".join(cells))
        parts.extend(_extract_docx_xml_text(file_bytes))
        return "\n".join(_dedupe_lines(parts))
    except Exception as exc:
        raise ResumeParseError(f"DOCX 解析失败：{exc}") from exc


def _extract_docx_xml_text(file_bytes: bytes) -> list[str]:
    xml_paths = (
        "word/document.xml",
        "word/header",
        "word/footer",
        "word/footnotes.xml",
        "word/endnotes.xml",
        "word/comments.xml",
    )
    try:
        with ZipFile(BytesIO(file_bytes)) as package:
            names = [
                name
                for name in package.namelist()
                if name == "word/document.xml"
                or name.startswith(xml_paths[1])
                or name.startswith(xml_paths[2])
                or name in xml_paths[3:]
            ]
            extracted: list[str] = []
            for name in names:
                extracted.extend(_extract_paragraph_text(package.read(name)))
            return extracted
    except (BadZipFile, KeyError, ElementTree.ParseError):
        return []


def _extract_paragraph_text(xml_bytes: bytes) -> list[str]:
    namespace = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    root = ElementTree.fromstring(xml_bytes)
    paragraphs: list[str] = []
    for paragraph in root.iter(f"{{{namespace['w']}}}p"):
        text = "".join(node.text or "" for node in paragraph.iter(f"{{{namespace['w']}}}t"))
        if text.strip():
            paragraphs.append(text.strip())
    if paragraphs:
        return paragraphs
    return [
        node.text.strip()
        for node in root.iter(f"{{{namespace['w']}}}t")
        if node.text and node.text.strip()
    ]


def _dedupe_lines(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for line in lines:
        normalized = " ".join(line.split())
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result


def _normalize_text(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()

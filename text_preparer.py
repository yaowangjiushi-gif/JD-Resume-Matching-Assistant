from __future__ import annotations

JD_PRIORITY_TERMS = (
    "岗位",
    "职责",
    "要求",
    "任职",
    "技能",
    "加分",
    "优先",
    "熟悉",
    "精通",
    "经验",
    "负责",
    "能力",
    "python",
    "sql",
    "excel",
    "数据",
    "分析",
)

RESUME_PRIORITY_TERMS = (
    "技能",
    "项目",
    "工作",
    "经历",
    "教育",
    "证书",
    "熟悉",
    "掌握",
    "负责",
    "开发",
    "分析",
    "数据",
    "python",
    "sql",
    "excel",
)


def prepare_jd_for_quick_match(text: str, max_chars: int) -> tuple[str, bool]:
    return prepare_text_for_quick_match(text, max_chars, JD_PRIORITY_TERMS)


def prepare_resume_for_quick_match(text: str, max_chars: int) -> tuple[str, bool]:
    return prepare_text_for_quick_match(text, max_chars, RESUME_PRIORITY_TERMS)


def prepare_text_for_quick_match(
    text: str,
    max_chars: int,
    priority_terms: tuple[str, ...],
) -> tuple[str, bool]:
    normalized = normalize_text(text)
    if len(normalized) <= max_chars:
        return normalized, False

    lines = normalized.splitlines()
    priority_lines = [line for line in lines if _has_priority(line, priority_terms)]
    selected = _dedupe(lines[:8] + priority_lines + lines[8:24])
    prepared = "\n".join(selected)
    if len(prepared) < max_chars * 0.65:
        selected_set = set(selected)
        for line in lines:
            if line not in selected_set:
                selected.append(line)
                selected_set.add(line)
            if len("\n".join(selected)) >= max_chars:
                break
        prepared = "\n".join(selected)
    return prepared[:max_chars], True


def normalize_text(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _has_priority(line: str, priority_terms: tuple[str, ...]) -> bool:
    lowered = line.lower()
    return any(term in lowered for term in priority_terms)


def _dedupe(lines: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for line in lines:
        normalized = line.strip()
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(normalized)
    return result

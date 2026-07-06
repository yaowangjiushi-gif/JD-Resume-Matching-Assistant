from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any


@dataclass(frozen=True)
class MatchReport:
    total_score: int
    skill_score: int
    experience_score: int
    keyword_coverage: int
    matched_keywords: list[str]
    weak_or_missing_keywords: list[str]
    suggestions: list[str]


def build_match_report(jd_profile: dict[str, Any], resume_profile: dict[str, Any]) -> MatchReport:
    jd_skills = _unique(
        _as_list(jd_profile.get("required_skills"))
        + _as_list(jd_profile.get("preferred_skills"))
        + _as_list(jd_profile.get("tool_requirements"))
    )
    resume_skills = _unique(
        _as_list(resume_profile.get("skills"))
        + _as_list(resume_profile.get("tools"))
        + _as_list(resume_profile.get("keywords"))
    )
    jd_experience = _unique(
        _as_list(jd_profile.get("core_responsibilities"))
        + _as_list(jd_profile.get("experience_requirements"))
        + _as_list(jd_profile.get("industry_requirements"))
    )
    resume_experience = _unique(
        _as_list(resume_profile.get("experiences"))
        + _as_list(resume_profile.get("projects"))
        + _as_list(resume_profile.get("industries"))
    )
    jd_keywords = _unique(_as_list(jd_profile.get("keywords")) + jd_skills + jd_experience)
    resume_keywords = _unique(_as_list(resume_profile.get("keywords")) + resume_skills + resume_experience)

    skill_matches, skill_missing = _match_terms(jd_skills, resume_skills)
    exp_matches, exp_missing = _match_terms(jd_experience, resume_experience)
    keyword_matches, keyword_missing = _match_terms(jd_keywords, resume_keywords)

    skill_score = _coverage_score(len(skill_matches), len(jd_skills))
    experience_score = _coverage_score(len(exp_matches), len(jd_experience))
    keyword_coverage = _coverage_score(len(keyword_matches), len(jd_keywords))
    total_score = round(skill_score * 0.5 + experience_score * 0.35 + keyword_coverage * 0.15)

    weak_or_missing = _unique(skill_missing + exp_missing + keyword_missing)[:20]
    suggestions = _build_suggestions(skill_missing, exp_missing, total_score)

    return MatchReport(
        total_score=total_score,
        skill_score=skill_score,
        experience_score=experience_score,
        keyword_coverage=keyword_coverage,
        matched_keywords=_unique(skill_matches + exp_matches + keyword_matches)[:30],
        weak_or_missing_keywords=weak_or_missing,
        suggestions=suggestions,
    )


def report_to_markdown(report: MatchReport, jd_profile: dict[str, Any]) -> str:
    lines = [
        "# 简历匹配报告",
        "",
        f"**岗位标题：** {jd_profile.get('job_title') or '未识别'}",
        "",
        "## 匹配分",
        f"- 总匹配分：{report.total_score}/100",
        f"- 技能匹配分：{report.skill_score}/100",
        f"- 经验匹配分：{report.experience_score}/100",
        f"- 关键词覆盖率：{report.keyword_coverage}/100",
        "",
        "## 已匹配关键词",
        _format_list(report.matched_keywords),
        "",
        "## 缺失或弱匹配关键词",
        _format_list(report.weak_or_missing_keywords),
        "",
        "## 优化建议",
        _format_list(report.suggestions),
    ]
    return "\n".join(lines)


def _match_terms(required: list[str], candidate: list[str]) -> tuple[list[str], list[str]]:
    matched: list[str] = []
    missing: list[str] = []
    for term in required:
        if _has_match(term, candidate):
            matched.append(term)
        else:
            missing.append(term)
    return matched, missing


def _has_match(term: str, candidates: list[str]) -> bool:
    normalized = _normalize(term)
    if not normalized:
        return False
    for candidate in candidates:
        other = _normalize(candidate)
        if not other:
            continue
        if normalized in other or other in normalized:
            return True
        if SequenceMatcher(None, normalized, other).ratio() >= 0.72:
            return True
    return False


def _coverage_score(matched_count: int, total_count: int) -> int:
    if total_count <= 0:
        return 0
    return min(100, round((matched_count / total_count) * 100))


def _build_suggestions(skill_missing: list[str], exp_missing: list[str], total_score: int) -> list[str]:
    suggestions: list[str] = []
    if total_score >= 80:
        suggestions.append("整体匹配度较高，建议在简历摘要和核心技能区优先呈现岗位高频关键词。")
    elif total_score >= 60:
        suggestions.append("匹配度中等，建议强化与岗位职责直接相关的项目、工具和业务场景表述。")
    else:
        suggestions.append("匹配度偏低，建议先确认该岗位是否符合当前经历方向，再补充可证明的相关经验。")
    if skill_missing:
        suggestions.append(f"技能侧重点可补强：{', '.join(skill_missing[:8])}。")
    if exp_missing:
        suggestions.append(f"经历表达可贴近这些职责：{', '.join(exp_missing[:5])}。")
    suggestions.append("不要新增无法证明的公司、项目、证书或具体业绩数字；可把已有经历改写得更贴近 JD。")
    return suggestions


def _as_list(value: Any) -> list[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str) and value.strip():
        return [value.strip()]
    return []


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        normalized = _normalize(value)
        if normalized and normalized not in seen:
            seen.add(normalized)
            result.append(value.strip())
    return result


def _normalize(value: str) -> str:
    return "".join(str(value).lower().split())


def _format_list(values: list[str]) -> str:
    if not values:
        return "- 暂无"
    return "\n".join(f"- {value}" for value in values)

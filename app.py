from __future__ import annotations

import time

import streamlit as st

from exporter import build_markdown_export, markdown_to_docx_bytes
from llm_client import LLMConfigError, LLMResponseError, OpenAICompatibleClient
from matcher import build_match_report, report_to_markdown
from prompts import (
    QUICK_MATCH_SYSTEM_PROMPT,
    RESUME_DRAFT_SYSTEM_PROMPT,
    build_quick_match_user_prompt,
    build_resume_draft_user_prompt,
)
from resume_parser import ResumeParseError, parse_resume_file_with_metadata
from text_preparer import prepare_jd_for_quick_match, prepare_resume_for_quick_match


st.set_page_config(page_title="简历匹配助手", page_icon="CV", layout="wide")

MAX_JD_CHARS = 4500
MAX_RESUME_CHARS = 7000


def main() -> None:
    st.title("简历匹配助手")
    st.caption("先快速生成匹配报告，再按需生成中文定制简历草稿。")
    _init_state()

    with st.sidebar:
        st.header("配置检查")
        st.write("请在 `.env` 中配置 `MIMO_API_KEY`、`MIMO_BASE_URL`、`MIMO_MODEL`。")
        st.write("快速匹配默认每步最多等 60 秒，可用 `MIMO_QUICK_TIMEOUT_SECONDS` 调整。")
        st.write("生成简历默认最多等 180 秒，可用 `MIMO_TIMEOUT_SECONDS` 调整。")
        st.info("应用不会保存简历、JD 或历史记录。")

    left, right = st.columns([1, 1])
    with left:
        jd_text = st.text_area("岗位 JD", height=360, placeholder="把岗位描述粘贴到这里...")
    with right:
        uploaded_file = st.file_uploader("上传简历 PDF/DOCX", type=["pdf", "docx"])
        fallback_resume_text = st.text_area(
            "或粘贴简历文本",
            height=290,
            placeholder="如果文件解析失败，可以直接粘贴简历文本。",
        )

    resume_text = render_resume_parse_preview(uploaded_file, fallback_resume_text)

    actions = st.columns([1, 1])
    with actions[0]:
        if st.button("快速匹配", type="primary", use_container_width=True):
            run_matching(jd_text, resume_text)
    with actions[1]:
        can_generate = bool(st.session_state.get("report_markdown"))
        if st.button("生成完整简历草稿", use_container_width=True, disabled=not can_generate):
            run_resume_generation()

    render_results_from_state()


def render_resume_parse_preview(uploaded_file, fallback_resume_text: str) -> str:
    if uploaded_file is not None:
        try:
            parsed = parse_resume_file_with_metadata(uploaded_file.name, uploaded_file.getvalue())
        except ResumeParseError as exc:
            st.error(str(exc))
            fallback = fallback_resume_text.strip()
            if fallback:
                st.info("已改用粘贴的简历文本。")
                return fallback
            return ""
        st.success(f"已识别 {parsed.file_type} 简历，提取 {parsed.char_count} 个字符。")
        if parsed.warning:
            st.warning(parsed.warning)
        with st.expander("查看简历文本预览", expanded=False):
            st.text(parsed.preview)
        return parsed.text

    fallback = fallback_resume_text.strip()
    if fallback:
        st.info(f"已使用粘贴的简历文本，约 {len(fallback)} 个字符。")
    return fallback


def run_matching(jd_text: str, resume_text: str) -> None:
    jd_text = jd_text.strip()
    if not jd_text:
        st.error("请先粘贴岗位 JD。")
        return

    if not resume_text:
        st.error("请上传简历文件，或粘贴简历文本。")
        return

    jd_for_llm, jd_truncated = prepare_jd_for_quick_match(jd_text, MAX_JD_CHARS)
    resume_for_llm, resume_truncated = prepare_resume_for_quick_match(resume_text, MAX_RESUME_CHARS)
    if jd_truncated or resume_truncated:
        st.warning("输入内容较长，已优先抽取关键词相关段落进行快速匹配，避免 API 超时。")

    try:
        client = OpenAICompatibleClient()
        client.timeout = client.config.quick_timeout_seconds
    except LLMConfigError as exc:
        st.error(str(exc))
        st.stop()

    status = st.status("正在快速匹配...", expanded=True)
    try:
        status.write(
            f"快速匹配将分析 JD {len(jd_for_llm)} 字、简历 {len(resume_for_llm)} 字；"
            f"每个模型步骤最多等待 {client.timeout} 秒。"
        )
        profiles = _timed_chat_json(
            status,
            "提取岗位和简历关键词",
            client,
            QUICK_MATCH_SYSTEM_PROMPT,
            build_quick_match_user_prompt(jd_for_llm, resume_for_llm),
        )
        jd_profile = profiles.get("jd_profile")
        resume_profile = profiles.get("resume_profile")
        if not isinstance(jd_profile, dict) or not isinstance(resume_profile, dict):
            raise LLMResponseError("模型返回结果缺少 jd_profile 或 resume_profile，请重试。")
        status.write("计算匹配分")
        match_report = build_match_report(jd_profile, resume_profile)
        report_markdown = report_to_markdown(match_report, jd_profile)
        _save_match_state(
            jd_text=jd_for_llm,
            resume_text=resume_for_llm,
            match_report=match_report,
            report_markdown=report_markdown,
        )
        status.update(label="匹配完成", state="complete")
    except (LLMConfigError, LLMResponseError) as exc:
        status.update(label="匹配失败", state="error")
        st.error(str(exc))
        return
    except Exception as exc:
        status.update(label="匹配失败", state="error")
        st.error(f"处理失败：{exc}")
        return


def run_resume_generation() -> None:
    try:
        client = OpenAICompatibleClient()
    except LLMConfigError as exc:
        st.error(str(exc))
        return

    status = st.status("正在生成完整简历草稿...", expanded=True)
    try:
        start = time.perf_counter()
        status.write(f"调用模型生成简历草稿，最多等待 {client.timeout} 秒。")
        resume_draft = client.chat(
            RESUME_DRAFT_SYSTEM_PROMPT,
            build_resume_draft_user_prompt(
                st.session_state["last_jd_text"],
                st.session_state["last_resume_text"],
                st.session_state["report_markdown"],
            ),
            temperature=0.35,
        )
        st.session_state["resume_draft"] = resume_draft
        status.write(f"生成完成，用时 {time.perf_counter() - start:.1f} 秒。")
        status.update(label="简历草稿生成完成", state="complete")
    except (LLMConfigError, LLMResponseError) as exc:
        status.update(label="简历草稿生成失败", state="error")
        st.error(str(exc))
    except Exception as exc:
        status.update(label="简历草稿生成失败", state="error")
        st.error(f"处理失败：{exc}")


def render_results_from_state() -> None:
    if not st.session_state.get("report_markdown"):
        return

    match_report = st.session_state["match_report"]
    report_markdown = st.session_state["report_markdown"]
    resume_draft = st.session_state.get("resume_draft", "")

    st.subheader("匹配结果")
    score_col, skill_col, exp_col, keyword_col = st.columns(4)
    score_col.metric("总匹配分", f"{match_report.total_score}/100")
    skill_col.metric("技能匹配", f"{match_report.skill_score}/100")
    exp_col.metric("经验匹配", f"{match_report.experience_score}/100")
    keyword_col.metric("关键词覆盖", f"{match_report.keyword_coverage}/100")

    tab_report, tab_resume, tab_export = st.tabs(["匹配报告", "简历草稿", "导出"])
    with tab_report:
        st.markdown(report_markdown)
    with tab_resume:
        if resume_draft:
            st.markdown(resume_draft)
        else:
            st.info("匹配报告已完成。点击上方“生成完整简历草稿”后，这里会显示定制简历。")
            if st.button("现在生成完整简历草稿", key="generate_draft_in_results"):
                run_resume_generation()
                st.rerun()
    with tab_export:
        export_markdown = build_markdown_export(report_markdown, resume_draft)
        st.download_button(
            "下载 Markdown",
            data=export_markdown.encode("utf-8"),
            file_name="resume_match_report.md",
            mime="text/markdown",
            use_container_width=True,
        )
        if resume_draft:
            docx_bytes = markdown_to_docx_bytes(export_markdown)
            st.download_button(
                "下载 DOCX",
                data=docx_bytes,
                file_name="targeted_resume_draft.docx",
                mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                use_container_width=True,
            )
        else:
            st.caption("生成完整简历草稿后，可导出 DOCX。")


def _init_state() -> None:
    defaults = {
        "match_report": None,
        "report_markdown": "",
        "resume_draft": "",
        "last_jd_text": "",
        "last_resume_text": "",
    }
    for key, value in defaults.items():
        st.session_state.setdefault(key, value)


def _save_match_state(
    jd_text: str,
    resume_text: str,
    match_report,
    report_markdown: str,
) -> None:
    st.session_state["last_jd_text"] = jd_text
    st.session_state["last_resume_text"] = resume_text
    st.session_state["match_report"] = match_report
    st.session_state["report_markdown"] = report_markdown
    st.session_state["resume_draft"] = ""


def _timed_chat_json(
    status,
    label: str,
    client: OpenAICompatibleClient,
    system_prompt: str,
    user_prompt: str,
) -> dict:
    start = time.perf_counter()
    status.write(f"{label}...")
    result = client.chat_json(
        system_prompt,
        user_prompt,
        temperature=0,
        retries=0,
    )
    status.write(f"{label}完成，用时 {time.perf_counter() - start:.1f} 秒。")
    return result


if __name__ == "__main__":
    main()

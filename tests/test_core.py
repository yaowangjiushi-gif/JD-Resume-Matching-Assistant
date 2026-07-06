import unittest
from io import BytesIO

from docx import Document
from exporter import build_markdown_export, markdown_to_docx_bytes
from matcher import build_match_report
from resume_parser import parse_resume_file_with_metadata
from text_preparer import prepare_jd_for_quick_match


class MatchReportTests(unittest.TestCase):
    def test_scores_partial_match(self):
        jd = {
            "required_skills": ["Python", "SQL"],
            "preferred_skills": ["Streamlit"],
            "core_responsibilities": ["数据分析"],
            "keywords": ["Python", "SQL", "数据分析"],
        }
        resume = {
            "skills": ["Python", "Excel"],
            "tools": ["Streamlit"],
            "experiences": ["数据分析项目"],
            "keywords": ["Python", "Streamlit"],
        }

        report = build_match_report(jd, resume)

        self.assertEqual(report.total_score, 80)
        self.assertIn("SQL", report.weak_or_missing_keywords)
        self.assertIn("Python", report.matched_keywords)

    def test_empty_requirements_do_not_crash(self):
        report = build_match_report({}, {})

        self.assertEqual(report.total_score, 0)
        self.assertEqual(report.skill_score, 0)
        self.assertEqual(report.experience_score, 0)


class ExporterTests(unittest.TestCase):
    def test_markdown_and_docx_export(self):
        markdown = build_markdown_export("# 报告\n\n- 匹配", "# 简历\n\n- 要点")
        docx_bytes = markdown_to_docx_bytes(markdown)

        self.assertIn("# 针对岗位的简历草稿", markdown)
        self.assertGreater(len(docx_bytes), 1000)


class ResumeParserTests(unittest.TestCase):
    def test_docx_parser_reads_body_table_and_header(self):
        document = Document()
        document.sections[0].header.paragraphs[0].text = "页眉关键词 Python"
        document.add_paragraph("正文关键词 SQL")
        table = document.add_table(rows=1, cols=2)
        table.cell(0, 0).text = "表格关键词"
        table.cell(0, 1).text = "Pandas"
        output = BytesIO()
        document.save(output)

        parsed = parse_resume_file_with_metadata("resume.docx", output.getvalue())

        self.assertIn("页眉关键词 Python", parsed.text)
        self.assertIn("正文关键词 SQL", parsed.text)
        self.assertIn("表格关键词", parsed.text)
        self.assertIn("Pandas", parsed.text)


class TextPreparerTests(unittest.TestCase):
    def test_prepare_quick_match_keeps_priority_lines(self):
        text = "\n".join([f"普通描述 {index}" for index in range(100)])
        text += "\n任职要求：熟悉 Python、SQL、数据分析和可视化。"

        prepared, truncated = prepare_jd_for_quick_match(text, 160)

        self.assertTrue(truncated)
        self.assertIn("Python", prepared)
        self.assertLessEqual(len(prepared), 160)


if __name__ == "__main__":
    unittest.main()

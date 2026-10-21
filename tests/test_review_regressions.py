"""Regression coverage for session paths, pattern validation and empty exports."""
import ast
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "server"))
import config

TEST_LOG_ROOT = os.path.join(tempfile.gettempdir(), "steaimct-tutor-test-logs")
os.makedirs(TEST_LOG_ROOT, exist_ok=True)
config.ANALYSIS_LOG_FILE = os.path.join(TEST_LOG_ROOT, "analysis-log.txt")
config.MISTRAL_PROMPT_LOG_FILE = os.path.join(TEST_LOG_ROOT, "mistral-prompt-log.txt")

import export_service
import mistral_service
import step3_service
import text_utils


class ReviewRegressions(unittest.TestCase):
    def test_python_sources_and_default_countries(self):
        root = Path(__file__).resolve().parents[1]
        for folder in (root / "app" / "server", root / "tests"):
            for source in folder.glob("*.py"):
                with self.subTest(source=source.name):
                    ast.parse(source.read_text(encoding="utf-8-sig"))
        tree = ast.parse((root / "app" / "server" / "app.py").read_text(encoding="utf-8-sig"))
        default = next(node.value for node in ast.walk(tree) if isinstance(node, ast.Assign)
                       and any(isinstance(target, ast.Name) and target.id == "default_config" for target in node.targets))
        countries = ast.literal_eval(default)["countries"]
        self.assertIn("Italy", countries)
        self.assertIn("Germany", countries)

    def test_docx_and_pdf_export_smoke(self):
        with tempfile.TemporaryDirectory() as root:
            context = {"draft": {"title": "Lesson plan"}}
            docx_path = os.path.join(root, "lesson.docx")
            pdf_path = os.path.join(root, "lesson.pdf")
            export_service.build_docx_export(context, docx_path)
            export_service.validate_export_file(docx_path, "DOCX")
            export_service.build_pdf_export(context, pdf_path)
            export_service.validate_export_file(pdf_path, "PDF")

    def test_public_paths_remain_inside_root(self):
        with tempfile.TemporaryDirectory() as root:
            for path in ("../secret", "..%5csecret", "%2fsecret", "C:%5csecret", "x:stream", "%00"):
                with self.subTest(path=path):
                    self.assertIsNone(text_utils.resolve_public_file(root, path))
            self.assertEqual(text_utils.resolve_public_file(root, "assets/%C5%BEiaci.txt"),
                             os.path.join(root, "assets", "žiaci.txt"))

    def test_session_paths_reject_traversal_and_reserved_names(self):
        for session in ("../escape", "..\\escape", "C:\\escape", "/escape", "CON", "NUL", "COM1", "x:stream", ""):
            with self.subTest(session=session):
                self.assertEqual(step3_service.step3_state_path(session), "")
                self.assertEqual(step3_service.step3_conversation_log_path(session), "")
                self.assertFalse(step3_service.save_step3_state(session, {}))

    def test_unicode_session_roundtrip(self):
        with tempfile.TemporaryDirectory() as root, patch.object(config, "STEP3_STATE_ROOT", root):
            state = {"draft": {"reflection": "Žáci porovnávají výsledky."}}
            self.assertTrue(step3_service.save_step3_state("žiaci-123", state))
            self.assertEqual(step3_service.load_step3_state("žiaci-123"), state)
            self.assertEqual(os.path.dirname(step3_service.step3_conversation_log_path("žiaci-123")), root)

    def test_patterns_count_distinct_locations_and_limit_valid_results(self):
        invalid = {"locations": ["Activity 1", "Activity 1", None, {}]}
        valid = {"locations": ["Activity 1", "Activity 2"], "refinement_candidate": "false"}
        results = mistral_service.normalize_patterns_across_lesson([invalid] * 4 + [valid] * 6)
        self.assertEqual(len(results), 4)
        self.assertEqual(results[0]["locations"], ["Activity 1", "Activity 2"])
        self.assertFalse(results[0]["refinement_candidate"])

    def test_blank_discussions_do_not_create_empty_headings(self):
        with tempfile.TemporaryDirectory() as root:
            target = os.path.join(root, "analysis.docx")
            discussions = {"empty": {"pointTitle": "Empty heading", "summary": "  ", "messages": [{"text": "\n"}]}}
            export_service.build_analysis_docx({}, {}, discussions, [], target)
            text = "\n".join(p.text for p in export_service.Document(target).paragraphs)
            self.assertIn("Nothing was discussed.", text)
            self.assertNotIn("Empty heading", text)

import contextlib
import io
import os
import shutil
import ssl
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import MagicMock, patch


ROOT = Path(__file__).resolve().parents[1]
SERVER_ROOT = ROOT / "app" / "server"
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

import config

TEST_LOG_ROOT = os.path.join(tempfile.gettempdir(), "steaimct-tutor-test-logs")
os.makedirs(TEST_LOG_ROOT, exist_ok=True)
config.ANALYSIS_LOG_FILE = os.path.join(TEST_LOG_ROOT, "analysis-log.txt")
config.MISTRAL_PROMPT_LOG_FILE = os.path.join(TEST_LOG_ROOT, "mistral-prompt-log.txt")

import email_service
import export_service
import file_extractors
import logging_utils
import mistral_service
import settings_service
import step2_service
import text_utils


class ConfigTests(unittest.TestCase):
    def test_load_env_file_reads_all_supported_values_and_keeps_local_key_priority(self):
        temp_dir = tempfile.mkdtemp(prefix="steaimct-config-test-")
        env_path = os.path.join(temp_dir, ".env")
        key_path = os.path.join(temp_dir, "mistral_api_key.txt")
        original_values = {
            "ENV_FILE": config.ENV_FILE,
            "MISTRAL_API_KEY_FILE": config.MISTRAL_API_KEY_FILE,
        }
        try:
            Path(env_path).write_text(
                "\n".join([
                    "MISTRAL_API_KEY=env-key",
                    "MISTRAL_API_URL=https://example.test/v1",
                    "MISTRAL_MODEL=test-model",
                    "SMTP_HOST=smtp.example.test",
                    "SMTP_PORT=2525",
                    "SMTP_USERNAME=mailer",
                    "SMTP_PASSWORD=secret",
                    "SMTP_USE_TLS=false",
                    "SMTP_USE_SSL=true",
                    "MAIL_FROM_ADDRESS=from@example.test",
                    "MAIL_TO_ADDRESS=to@example.test",
                ])
                + "\n",
                encoding="utf-8",
            )
            Path(key_path).write_text("local-key\n", encoding="utf-8")
            config.ENV_FILE = env_path
            config.MISTRAL_API_KEY_FILE = key_path

            with patch.dict(os.environ, {}, clear=True):
                config.load_env_file()

            self.assertEqual(config.MISTRAL_API_KEY, "local-key")
            self.assertEqual(config.MISTRAL_API_URL, "https://example.test/v1")
            self.assertEqual(config.MISTRAL_MODEL, "test-model")
            self.assertEqual(config.SMTP_HOST, "smtp.example.test")
            self.assertEqual(config.SMTP_PORT, 2525)
            self.assertEqual(config.SMTP_USERNAME, "mailer")
            self.assertEqual(config.SMTP_PASSWORD, "secret")
            self.assertFalse(config.SMTP_USE_TLS)
            self.assertTrue(config.SMTP_USE_SSL)
            self.assertEqual(config.MAIL_FROM_ADDRESS, "from@example.test")
            self.assertEqual(config.MAIL_TO_ADDRESS, "to@example.test")
        finally:
            config.ENV_FILE = original_values["ENV_FILE"]
            config.MISTRAL_API_KEY_FILE = original_values["MISTRAL_API_KEY_FILE"]
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_load_env_file_handles_invalid_port_and_missing_key_file(self):
        temp_dir = tempfile.mkdtemp(prefix="steaimct-config-error-test-")
        env_path = os.path.join(temp_dir, ".env")
        missing_key_path = os.path.join(temp_dir, "missing-key.txt")
        original_values = {
            "ENV_FILE": config.ENV_FILE,
            "MISTRAL_API_KEY_FILE": config.MISTRAL_API_KEY_FILE,
        }
        try:
            Path(env_path).write_text("SMTP_PORT=not-a-port\n", encoding="utf-8")
            config.ENV_FILE = env_path
            config.MISTRAL_API_KEY_FILE = missing_key_path
            output = io.StringIO()
            with contextlib.redirect_stdout(output), patch.dict(os.environ, {}, clear=True):
                config.load_env_file()

            self.assertIsNone(config.MISTRAL_API_KEY)
            self.assertEqual(config.SMTP_PORT, config.DEFAULT_SMTP_PORT)
            self.assertIn("Invalid SMTP_PORT", output.getvalue())
        finally:
            config.ENV_FILE = original_values["ENV_FILE"]
            config.MISTRAL_API_KEY_FILE = original_values["MISTRAL_API_KEY_FILE"]
            shutil.rmtree(temp_dir, ignore_errors=True)


class FileExtractorTests(unittest.TestCase):
    def test_extract_text_from_path_object_and_mixed_case_extension(self):
        with tempfile.TemporaryDirectory(prefix="steaimct-extract-test-", dir=ROOT / "tests") as temp_dir:
            source = Path(temp_dir) / "lesson.TXT"
            source.write_text("café Žiaci", encoding="utf-8")

            self.assertEqual(file_extractors.extract_text_from_file(source), "café Žiaci")


class TextUtilsTests(unittest.TestCase):
    def test_logging_handles_unicode_on_legacy_console_encoding(self):
        output = io.BytesIO()
        stream = type("LegacyConsole", (), {})()
        stream.encoding = "cp1252"
        stream.buffer = output
        stream.write = lambda value: output.write(value.encode("cp1252"))
        stream.flush = lambda: None

        with patch.object(logging_utils.sys, "stdout", stream):
            logging_utils.log_message("Unicode test: ň")

        self.assertIn("Unicode test", output.getvalue().decode("cp1252"))

    def test_logging_redacts_api_keys_and_bearer_tokens(self):
        original_key = config.MISTRAL_API_KEY
        config.MISTRAL_API_KEY = "test-secret-api-key-123"
        try:
            redacted = logging_utils.redact_secrets(
                "MISTRAL_API_KEY=test-secret-api-key-123 Authorization: Bearer test-secret-api-key-123"
            )
            self.assertNotIn("test-secret-api-key-123", redacted)
            self.assertIn("MISTRAL_API_KEY=[REDACTED]", redacted)
            self.assertIn("[REDACTED]", redacted)
        finally:
            config.MISTRAL_API_KEY = original_key

    def test_parse_subjects_value_accepts_json_and_delimited_text(self):
        self.assertEqual(text_utils.parse_subjects_value('["Arts", "Physics"]'), ["Arts", "Physics"])
        self.assertEqual(text_utils.parse_subjects_value("Arts; Physics, Arts"), ["Arts", "Physics"])

    def test_build_conversation_text_formats_messages(self):
        conversation = [
            {"role": "tutor", "text": "Hello", "time": "10:00"},
            {"role": "teacher", "text": "Please adapt it"},
        ]
        text = text_utils.build_conversation_text(conversation)
        self.assertIn("[10:00] tutor: Hello", text)
        self.assertIn("teacher: Please adapt it", text)


class Step2ServiceTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.mkdtemp(prefix="steaimct-test-")
        self.original_curricula_root = config.CURRICULA_ROOT
        self.original_amendments_root = config.AMENDMENTS_ROOT
        config.CURRICULA_ROOT = os.path.join(self.temp_dir, "curricula")
        config.AMENDMENTS_ROOT = os.path.join(self.temp_dir, "amendments")

    def tearDown(self):
        config.CURRICULA_ROOT = self.original_curricula_root
        config.AMENDMENTS_ROOT = self.original_amendments_root
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_ensure_step2_folder_structure_creates_country_and_subject_folders(self):
        result = step2_service.ensure_step2_folder_structure("Czech Republic", ["Informatics / CS", "Arts"])

        self.assertEqual(result["countrySlug"], "czech-republic")
        subject_slugs = [item["slug"] for item in result["subjects"]]
        self.assertEqual(subject_slugs, ["informatics-cs", "arts"])
        for item in result["subjects"]:
            self.assertTrue(os.path.isdir(item["curriculum"]))
            self.assertTrue(os.path.isdir(item["amendments"]))

    def test_ensure_step2_folder_structure_uses_unknown_subject_fallback(self):
        result = step2_service.ensure_step2_folder_structure("", [])

        self.assertEqual(result["countrySlug"], "unknown-country")
        self.assertEqual(result["subjects"][0]["slug"], "unknown-subject")

    def test_ensure_step2_folder_structure_works_under_unicode_user_path(self):
        unicode_root = os.path.join(self.temp_dir, "učiteľ-žluťoučký")
        config.CURRICULA_ROOT = os.path.join(unicode_root, "curricula")
        config.AMENDMENTS_ROOT = os.path.join(unicode_root, "amendments")

        result = step2_service.ensure_step2_folder_structure("Česká republika", ["Fyzika"])

        self.assertTrue(os.path.isdir(result["subjects"][0]["curriculum"]))
        self.assertTrue(os.path.isdir(result["subjects"][0]["amendments"]))
        self.assertEqual(result["countrySlug"], "ceska-republika")


class MistralServiceTests(unittest.TestCase):
    def test_tls_context_keeps_default_trust_and_adds_ca_bundle(self):
        context = MagicMock()
        with patch.object(mistral_service.ssl, "create_default_context", return_value=context) as defaults:
            with patch.object(mistral_service.certifi, "where", return_value="trusted-ca.pem"):
                self.assertIs(mistral_service.create_mistral_ssl_context(), context)
        defaults.assert_called_once_with()
        context.load_verify_locations.assert_called_once_with(cafile="trusted-ca.pem")

    def test_mistral_requests_use_verified_tls_for_analysis_and_startup_test(self):
        context = ssl.create_default_context()
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"hello"}}]}'
        with patch.object(config, "MISTRAL_API_KEY", "test-key"):
            with patch.object(mistral_service, "create_mistral_ssl_context", return_value=context):
                with patch.object(mistral_service.urllib.request, "urlopen", return_value=response) as request:
                    mistral_service.post_mistral_chat_completion({}, 12)
                    self.assertEqual(mistral_service.call_mistral_hello()["hello"], "hello")
        self.assertEqual(request.call_count, 2)
        for call in request.call_args_list:
            self.assertIs(call.kwargs["context"], context)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_tls_bundle_supplies_roots_when_python_default_store_is_empty(self):
        empty_context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        # Some managed runtimes preload an organization CA even in a fresh context.
        initial_roots = empty_context.cert_store_stats()["x509_ca"]
        with patch.object(mistral_service.ssl, "create_default_context", return_value=empty_context):
            context = mistral_service.create_mistral_ssl_context()
        self.assertGreater(context.cert_store_stats()["x509_ca"], initial_roots)
        self.assertEqual(context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(context.check_hostname)

    def test_privacy_prompt_excludes_role_labels_and_requires_consistent_evidence(self):
        prompt = (SERVER_ROOT / "prompts" / "analysis_system_prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Schüler:innen", prompt)
        self.assertIn("Gender-inclusive punctuation does not make a role label a name", prompt)
        self.assertIn("Never set it to true when the note says no personal data was found", prompt)
        self.assertIn("A genuine identifiable detail elsewhere", prompt)

    def test_unidentified_ct_requires_contextual_suggestions(self):
        prompt = (SERVER_ROOT / "prompts" / "analysis_system_prompt.txt").read_text(encoding="utf-8")
        self.assertNotIn("refinement must be empty", prompt)
        self.assertIn("For every Not identified entry, refinement is required", prompt)
        self.assertIn("proposed addition, not evidence", prompt)
        self.assertIn("selected subject, country/curriculum context, and grade/age", prompt)
        self.assertIn("If no goal-aligned addition is appropriate", prompt)

    def test_analysis_prompt_contains_computational_thinking_contract(self):
        prompt = (SERVER_ROOT / "prompts" / "analysis_system_prompt.txt").read_text(encoding="utf-8")

        for practice in mistral_service.COMPUTATIONAL_THINKING_PRACTICES:
            self.assertIn(practice, prompt)
        for status in ("Present", "Opportunity", "Not identified"):
            self.assertIn(status, prompt)
        for field in ("activity", "evidence", "limitation", "refinement"):
            self.assertIn(field, prompt)
        self.assertIn("learners perform", prompt)
        self.assertIn("keywords", prompt)
        self.assertIn("technology", prompt)
        self.assertIn("exactly six", prompt)

        discussion_prompt = (SERVER_ROOT / "prompts" / "analysis_discussion_system_prompt.txt").read_text(encoding="utf-8")
        self.assertIn("Discuss exactly one analysis point at a time", discussion_prompt)
        self.assertIn("include_in_download", discussion_prompt)
        self.assertIn("latest teacher message", discussion_prompt)
        self.assertIn("concrete adaptation proposal", discussion_prompt)
        self.assertIn("target grade lies within the document's grade range", prompt)
        self.assertIn("Do not judge a cross-curricular lesson as weakly aligned", prompt)
        self.assertIn("No explicit curriculum reference was found", prompt)
        self.assertIn("Never use generic refinements", prompt)
        self.assertIn("If the lesson plan contains a related learner activity", prompt)
        self.assertIn("recommended_timing", prompt)
        self.assertIn("timing_breakdown", prompt)
        self.assertIn("selected UI grade/age", prompt)
        self.assertIn("Every analysis_focus entry must include a concrete suggestion string", prompt)
        self.assertIn("patterns_across_lesson", prompt)
        self.assertIn("at least two distinct lesson activities", prompt)

    def test_analysis_prompt_prioritizes_selected_tutor_language(self):
        prompt = (SERVER_ROOT / "prompts" / "analysis_system_prompt.txt").read_text(encoding="utf-8")

        self.assertIn("selected preferred tutor language", prompt)
        self.assertIn("uploaded document", prompt)
        self.assertIn("human-readable value", prompt)
        self.assertIn("positive_note", prompt)
        self.assertIn("Evaluate target-group fit and subject fit as separate dimensions", prompt)
        self.assertIn("No explicit curriculum reference is not the same as curriculum misalignment", prompt)
        self.assertIn("If status is Opportunity, activity, evidence, limitation, and refinement are required", prompt)
        self.assertIn("Do not lower target-group scores when the selected grade is within the document's grade range", prompt)
        self.assertIn("exactly six", prompt)

    def test_normalize_computational_thinking_returns_all_practices_in_order(self):
        raw = [
            {
                "practice": "Algorithmic thinking",
                "status": "Present",
                "activity": "Activity 3",
                "evidence": "Learners write and compare step sequences.",
                "limitation": "",
                "refinement": "",
            },
            {
                "practice": "Decomposition",
                "status": "Opportunity",
                "activity": "Activity 2",
                "evidence": "Learners work on one complete design task.",
                "limitation": "The task is not split into smaller constraints.",
                "refinement": "Ask learners to divide the design into smaller constraints.",
                "positive_note": "Learners already plan the overall design before building it.",
            },
            {
                "practice": "Data / representation",
                "status": "Not identified",
                "activity": "",
                "evidence": "No learner data representation is described.",
                "refinement": "Proposed addition: learners record recipe comparisons in a table.",
            },
            {"practice": "Unknown practice", "status": "Present"},
        ]

        result = mistral_service.normalize_computational_thinking(raw)

        self.assertEqual(
            [item["practice"] for item in result],
            [
                "Decomposition",
                "Pattern recognition / generalisation",
                "Abstraction",
                "Algorithmic thinking",
                "Testing / debugging / evaluation",
                "Data / representation",
            ],
        )
        self.assertEqual(result[0]["status"], "Opportunity")
        self.assertEqual(result[0]["refinement"], "Ask learners to divide the design into smaller constraints.")
        self.assertEqual(result[0]["positive_note"], "Learners already plan the overall design before building it.")
        self.assertEqual(result[3]["evidence"], "Learners write and compare step sequences.")
        self.assertEqual(result[1]["status"], "Not identified")
        self.assertEqual(result[2]["activity"], "")
        self.assertEqual(result[5]["status"], "Not identified")
        self.assertIn("Proposed addition", result[5]["refinement"])

    def test_normalize_computational_thinking_defaults_malformed_values(self):
        result = mistral_service.normalize_computational_thinking(
            [{"practice": "Abstraction", "status": "Maybe", "evidence": 123}, "not an object"]
        )

        abstraction = result[2]
        self.assertEqual(abstraction["status"], "Not identified")
        self.assertEqual(abstraction["evidence"], "123")
        self.assertEqual(abstraction["activity"], "")
        self.assertEqual(result[0]["status"], "Not identified")

    def test_normalize_analysis_focus_fills_overview_from_detail_item(self):
        result = mistral_service.normalize_analysis_focus(
            {"target_group": {"status": "not suitable", "match_score": 2}},
            [{
                "id": "target_group",
                "items": [{
                    "short_explanation": "The document targets older learners.",
                    "suggested_next_action": "Adapt the activity for the selected grade.",
                }],
            }],
        )
        self.assertEqual(result["target_group"]["note"], "The document targets older learners.")
        self.assertEqual(result["target_group"]["suggestion"], "Adapt the activity for the selected grade.")

    def test_normalize_patterns_across_lesson_keeps_only_cross_lesson_patterns(self):
        result = mistral_service.normalize_patterns_across_lesson([
            {
                "id": "repeat-cycle",
                "title": "Repeated compare-evaluate cycle",
                "locations": ["Activity 2", "Activity 4"],
                "related_item_ids": ["goals:item-1", "steps:item-2"],
                "explanation": "Learners compare outcomes twice.",
                "relevance": "The reasoning structure recurs.",
                "evidence": ["Activity 2 evidence"],
                "ct_practices": ["Pattern recognition / generalisation", "Unknown"],
                "refinement_candidate": True,
            },
            {"title": "Isolated finding", "locations": ["Activity 1"]},
        ])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["id"], "repeat-cycle")
        self.assertEqual(result[0]["ct_practices"], ["Pattern recognition / generalisation"])

    def test_call_mistral_analysis_normalizes_computational_thinking_response(self):
        original_key = config.MISTRAL_API_KEY
        config.MISTRAL_API_KEY = "test-key"
        response = {
            "choices": [{
                "message": {
                    "content": '{"lesson_plan_summary": {}, "computational_thinking": [{"practice": "Abstraction", "status": "Present", "activity": "Activity 1", "evidence": "Learners remove irrelevant details."}]}'
                }
            }]
        }
        try:
            with patch.object(mistral_service, "post_mistral_chat_completion", return_value=response):
                result = mistral_service.call_mistral_analysis({"documentText": "lesson"})

            self.assertEqual(len(result["computational_thinking"]), 6)
            self.assertEqual(result["computational_thinking"][2]["status"], "Present")
            self.assertEqual(result["computational_thinking"][2]["activity"], "Activity 1")
            self.assertEqual(result["computational_thinking"][0]["status"], "Not identified")
        finally:
            config.MISTRAL_API_KEY = original_key

    def test_call_mistral_analysis_discussion_returns_structured_result(self):
        original_key = config.MISTRAL_API_KEY
        config.MISTRAL_API_KEY = "test-key"
        response = {
            "choices": [{
                "message": {
                    "content": '{"assistant_message": "The evidence supports keeping this point.", "decision": "Keep as is", "summary": "The teacher confirmed the timing is intentional.", "adaptation_proposal": "Keep the activity unchanged and document the timing rationale.", "include_in_download": true}'
                }
            }]
        }
        try:
            with patch.object(mistral_service, "post_mistral_chat_completion", return_value=response):
                result = mistral_service.call_mistral_analysis_discussion({
                    "point": {"title": "Timing"},
                    "user_message": "The timing is intentional."
                })

            self.assertEqual(result["decision"], "Keep as is")
            self.assertEqual(result["summary"], "The teacher confirmed the timing is intentional.")
            self.assertEqual(result["adaptation_proposal"], "Keep the activity unchanged and document the timing rationale.")
            self.assertTrue(result["include_in_download"])
        finally:
            config.MISTRAL_API_KEY = original_key

    def test_parse_json_response_block_repairs_common_model_mistakes(self):
        raw = """```json
        {summary: "ok", "done": True, "items": ["a",],}
        ```"""

        parsed, block = mistral_service.parse_json_response_block(raw)

        self.assertEqual(parsed["summary"], "ok")
        self.assertTrue(parsed["done"])
        self.assertEqual(parsed["items"], ["a"])
        self.assertIsInstance(block, str)

    def test_build_mistral_request_body_accepts_temperature_override(self):
        body = mistral_service.build_mistral_request_body("system", "user", temperature=0.7)

        self.assertEqual(body["temperature"], 0.7)

    def test_repair_mistral_json_skips_empty_content(self):
        with patch.object(mistral_service, "post_mistral_chat_completion") as post:
            self.assertEqual(mistral_service.repair_mistral_json_with_model("", "test", 1), "")
        post.assert_not_called()

    def test_build_step3_memory_summary_includes_recent_context(self):
        payload = {
            "sessionId": "abc123",
            "country": "Austria",
            "subjects": ["Physics"],
            "userMessage": "This takes longer.",
            "currentNode": {"label": "Time scope", "pointTitle": "Timing is tight"},
            "draft": {
                "changes": [
                    {
                        "title": "Split lesson",
                        "beforeValue": "90 min",
                        "afterValue": "2 lessons",
                        "reason": "Reduce pressure",
                    }
                ]
            },
            "conversation": [
                {"role": "teacher", "text": "Please split it.", "time": "12:00"}
            ],
        }

        summary = mistral_service.build_step3_memory_summary(payload)

        self.assertIn("Session: abc123", summary)
        self.assertIn("Current focus: Time scope - Timing is tight", summary)
        self.assertIn("Latest teacher reply: This takes longer.", summary)
        self.assertIn("Split lesson (90 min -> 2 lessons): Reduce pressure", summary)
        self.assertIn("[12:00] teacher: Please split it.", summary)

    def test_build_step3_memory_summary_can_limit_context(self):
        payload = {
            "conversation": [
                {"role": "teacher", "text": "Older message"},
                {"role": "tutor", "text": "Recent message"},
            ]
        }

        summary = mistral_service.build_step3_memory_summary(payload, context_length=1)

        self.assertNotIn("Older message", summary)
        self.assertIn("Recent message", summary)


class EmailServiceTests(unittest.TestCase):
    def test_build_change_steps_text_contains_only_change_package_content(self):
        context = {
            "sessionId": "mail-test",
            "sourceDocument": {"filename": "lesson.docx"},
            "draft": {
                "summary": "A short lesson summary.",
                "meta": {
                    "country": "Austria",
                    "subjects": ["Arts"],
                    "gradeRange": "2 to ?",
                    "ageRange": "7 to 8",
                },
                "changes": [
                    {
                        "title": "Add arts focus",
                        "source": "Steps",
                        "reason": "Selected subject is Arts.",
                        "beforeValue": "Build a ramp",
                        "afterValue": "Design and decorate a ramp",
                    }
                ],
            },
        }

        text = email_service.build_change_steps_text(context)

        self.assertIn("STEaiM-CT Tutor change steps", text)
        self.assertIn("Uploaded file: lesson.docx", text)
        self.assertIn("Subject(s): Arts", text)
        self.assertIn("1. Add arts focus @ Steps", text)
        self.assertIn("Before: Build a ramp", text)
        self.assertIn("After: Design and decorate a ramp", text)

    def test_build_analysis_points_text_formats_pros_and_cons(self):
        context = {
            "payload": {
                "analysis": {
                    "strengths": [{"title": "Clear goals", "short_explanation": "Goals are measurable."}],
                    "issues": [{"title": "Tight timing", "why_it_matters": "Transitions need more time."}],
                }
            }
        }

        pros = email_service.build_analysis_points_text(context, "strengths", "Pros")
        cons = email_service.build_analysis_points_text(context, "issues", "Cons")

        self.assertIn("1. Clear goals", pros)
        self.assertIn("Goals are measurable.", pros)
        self.assertIn("1. Tight timing", cons)
        self.assertIn("Transitions need more time.", cons)


class ExportServiceTests(unittest.TestCase):
    def test_build_analysis_docx_contains_structured_sections(self):
        output_path = os.path.join(tempfile.gettempdir(), "steaimct-analysis-test.docx")
        try:
            export_service.build_analysis_docx(
                {
                    "lesson_plan_summary": {
                        "short_summary": "Learners make and compare dough recipes.",
                        "detected_subjects": ["Chemistry"],
                    },
                    "analysis_focus": {
                        "curriculum_alignment": {"status": "plausible", "match_score": 6, "note": "No explicit reference."}
                    },
                    "patterns_across_lesson": [{
                        "title": "Repeated compare-evaluate cycle",
                        "locations": ["Activity 2", "Activity 4"],
                        "explanation": "Learners compare outcomes in both activities.",
                        "relevance": "The reasoning structure recurs.",
                        "evidence": ["Activity 2 evidence"],
                    }],
                    "computational_thinking": [{
                        "practice": "Data / representation",
                        "status": "Not identified",
                        "evidence": "No learner table is described.",
                        "refinement": "Proposed addition: learners record recipe comparisons in a table.",
                    }],
                    "categories": [],
                },
                {"filename": "lesson.docx", "country": "Austria", "subjects": ["Chemistry"], "gradeFrom": "2", "ageFrom": "7"},
                {},
                [],
                output_path,
            )
            with zipfile.ZipFile(output_path) as document:
                xml = document.read("word/document.xml").decode("utf-8")
            self.assertIn("Uploaded document", xml)
            self.assertIn("lesson.docx", xml)
            self.assertIn("Learners make and compare dough recipes", xml)
            self.assertIn("Curriculum alignment", xml)
            self.assertIn("Repeated compare-evaluate cycle", xml)
            self.assertIn("No learner table is described.", xml)
            self.assertIn("Proposed addition: learners record recipe comparisons in a table.", xml)
            self.assertIn("Discussion outcomes", xml)
            self.assertIn("Nothing was discussed.", xml)
        finally:
            if os.path.exists(output_path):
                os.remove(output_path)


class SettingsServiceTests(unittest.TestCase):
    def test_write_env_values_updates_existing_lines_and_preserves_others(self):
        temp_dir = tempfile.mkdtemp(prefix="steaimct-env-test-")
        env_path = os.path.join(temp_dir, ".env")
        try:
            with open(env_path, "w", encoding="utf-8") as env_file:
                env_file.write(
                    "\n".join([
                        "MISTRAL_API_KEY=old-key",
                        "# keep this comment",
                        "MISTRAL_MODEL=old-model",
                        "SMTP_HOST=smtp.example.test",
                    ])
                    + "\n"
                )

            settings_service.write_env_values({
                "MISTRAL_API_URL": "https://api.example.test/v1/chat/completions",
                "MISTRAL_MODEL": "new-model",
            }, path=env_path)

            content = Path(env_path).read_text(encoding="utf-8")
            self.assertIn("MISTRAL_API_KEY=old-key", content)
            self.assertIn("# keep this comment", content)
            self.assertIn("MISTRAL_MODEL=new-model", content)
            self.assertIn("SMTP_HOST=smtp.example.test", content)
            self.assertIn("MISTRAL_API_URL=https://api.example.test/v1/chat/completions", content)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)

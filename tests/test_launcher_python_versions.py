import pathlib
import os
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class LauncherPythonVersionTests(unittest.TestCase):
    def test_windows_launcher_preserves_crlf_without_bom(self):
        launcher = (ROOT / "start_tutor.bat").read_bytes()
        self.assertFalse(launcher.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\n", launcher.replace(b"\r\n", b""))
        self.assertNotIn(b"\r", launcher.replace(b"\r\n", b""))

    @unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe")
    def test_windows_cmd_can_call_launcher_helpers(self):
        launcher = (ROOT / "start_tutor.bat").read_bytes()
        with tempfile.TemporaryDirectory(prefix="launcher-labels-", dir=ROOT / "tests") as temp_dir:
            root = pathlib.Path(temp_dir)
            folder = root / "folder with spaces"
            target = folder / "empty.txt"
            harness = root / "check_labels.bat"
            prefix = (
                '@echo off\r\nsetlocal EnableExtensions DisableDelayedExpansion\r\n'
                f'call :ensure_dir "{folder}" || exit /b 21\r\n'
                f'call :ensure_file "{target}" || exit /b 22\r\n'
                f'call :require_file "{target}" "test file"\r\n'
                'exit /b %errorlevel%\r\n'
            )
            harness.write_bytes(prefix.encode("utf-8") + launcher)
            result = subprocess.run(
                [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(harness)],
                cwd=root, capture_output=True, timeout=15,
            )
            self.assertEqual(result.returncode, 0, repr(result.stdout + result.stderr))
            self.assertTrue(target.is_file())
            self.assertEqual(target.read_bytes(), b"")

    def test_windows_launcher_tries_default_python_before_pinned_fallbacks(self):
        launcher = (ROOT / "start_tutor.bat").read_text(encoding="utf-8")
        create_venv = launcher.split("\n:create_venv\n", 1)[1].split("\n:download_python_installer\n", 1)[0]

        self.assertIn("py -m venv", create_venv)
        self.assertLess(create_venv.index("py -m venv"), create_venv.index("py -3.12 -m venv"))

    def test_windows_launcher_falls_back_to_312_when_newer_python_packages_fail(self):
        launcher = (ROOT / "start_tutor.bat").read_text(encoding="utf-8")

        self.assertIn("Trying the tested Python 3.12 fallback", launcher)
        self.assertIn("sys.version_info.minor", launcher)
        self.assertIn("py -3.12 -m venv", launcher)

    def test_unix_launcher_rejects_versions_below_supported_minimum(self):
        launcher = (ROOT / "start_tutor.sh").read_text(encoding="utf-8")

        self.assertIn("sys.version_info >= (3, 11)", launcher)
        self.assertIn("Python 3.11 or newer", launcher)


if __name__ == "__main__":
    unittest.main()

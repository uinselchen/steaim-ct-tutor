import os
import pathlib
import subprocess
import tempfile
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class WindowsLauncherTests(unittest.TestCase):
    def test_batch_files_use_crlf_without_bom(self):
        for relative in ("start_tutor.bat", "run_tests.bat", "tutor1.1/start_tutor.bat"):
            with self.subTest(file=relative):
                content = (ROOT / relative).read_bytes()
                self.assertFalse(content.startswith(b"\xef\xbb\xbf"))
                remainder = content.replace(b"\r\n", b"")
                self.assertNotIn(b"\n", remainder)
                self.assertNotIn(b"\r", remainder)

    @unittest.skipUnless(os.name == "nt", "Requires Windows cmd.exe")
    def test_cmd_can_call_ensure_dir_and_ensure_file(self):
        for relative in ("start_tutor.bat", "tutor1.1/start_tutor.bat"):
            with self.subTest(file=relative), tempfile.TemporaryDirectory() as directory:
                folder = pathlib.Path(directory) / "folder with spaces"
                target = folder / "empty.txt"
                harness = pathlib.Path(directory) / "labels.bat"
                prefix = (
                    '@echo off\r\nsetlocal EnableExtensions DisableDelayedExpansion\r\n'
                    f'call :ensure_dir "{folder}" || exit /b 21\r\n'
                    f'call :ensure_file "{target}" || exit /b 22\r\n'
                    'exit /b %errorlevel%\r\n'
                )
                harness.write_bytes(prefix.encode("utf-8") + (ROOT / relative).read_bytes())
                result = subprocess.run(
                    [os.environ.get("COMSPEC", "cmd.exe"), "/d", "/c", str(harness)],
                    capture_output=True, timeout=15,
                )
                self.assertEqual(result.returncode, 0, repr(result.stdout + result.stderr))
                self.assertEqual(target.read_bytes(), b"")


if __name__ == "__main__":
    unittest.main()

import pathlib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[1]


class LauncherPythonVersionTests(unittest.TestCase):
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

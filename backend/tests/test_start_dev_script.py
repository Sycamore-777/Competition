import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


class StartDevScriptTests(unittest.TestCase):
    def test_child_process_stderr_is_streamed_without_stopping_parent_script(self):
        script = (ROOT / "scripts" / "start-dev.ps1").read_text(encoding="utf-8")

        self.assertIn("& $file @argList 2>&1", script)
        self.assertIn("Receive-Job -Job $job -ErrorAction Continue", script)
        self.assertIn("$script:DevJobs", script)

    def test_python_children_use_utf8_and_ports_are_checked(self):
        script = (ROOT / "scripts" / "start-dev.ps1").read_text(encoding="utf-8")

        self.assertIn('$env:PYTHONUTF8 = "1"', script)
        self.assertIn('$env:PYTHONIOENCODING = "utf-8"', script)
        self.assertIn("[switch]$StopExisting", script)
        self.assertIn("Assert-PortsAvailable $requiredPorts", script)
        self.assertIn(".\\scripts\\start-dev.ps1 -StopExisting", script)
        self.assertIn('$requiredPorts = @(9000, 8001)', script)
        self.assertIn('Start-DevJob "backend-9000"', script)
        self.assertIn('"--port", "9000"', script)

    def test_internal_backend_urls_default_to_main_backend_port_9000(self):
        script = (ROOT / "scripts" / "start-dev.ps1").read_text(encoding="utf-8")

        self.assertIn('$env:INTERNAL_API_BASE_URL = "http://127.0.0.1:9000"', script)


if __name__ == "__main__":
    unittest.main()

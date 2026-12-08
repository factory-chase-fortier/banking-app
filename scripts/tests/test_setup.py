"""Dependency-free regression tests for the Linux/macOS setup entry point."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SETUP_SCRIPT = Path(__file__).resolve().parents[1] / "setup.sh"
STUB = """#!{python}
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

name = Path(sys.argv[0]).name
args = sys.argv[1:]
is_venv = Path(sys.argv[0]).parent.parent.name == "venv"
with open(os.environ["SETUP_TEST_LOG"], "a") as log:
    log.write(json.dumps({{"command": name, "args": args, "cwd": os.getcwd()}}) + "\\n")
if name == "python":
    if args[0] == "-c":
        if is_venv and os.environ.get("SETUP_TEST_VENV_VERSION"):
            print(os.environ["SETUP_TEST_VENV_VERSION"])
            sys.exit(0)
        sys.exit(subprocess.call([{python!r}, *args]))
    if args[:2] == ["-m", "venv"]:
        target = Path(args[2]) / "bin" / "python"
        target.parent.mkdir(parents=True)
        shutil.copyfile(sys.argv[0], target)
        target.chmod(0o755)
    elif args[:2] == ["-m", "pip"]:
        if os.environ.get("SETUP_TEST_FAIL_PIP"):
            sys.exit(7)
    else:
        sys.exit("Unexpected Python command: " + repr(args))
elif name == "node" and os.environ.get("SETUP_TEST_FAIL_NODE"):
    sys.exit(8)
elif name == "npm" and os.environ.get("SETUP_TEST_FAIL_NPM"):
    sys.exit(9)
"""


class SetupTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.base = Path(self.temporary.name)
        self.repo = self.base / "repo with spaces"
        (self.repo / "scripts").mkdir(parents=True)
        (self.repo / "backend").mkdir()
        (self.repo / "frontend").mkdir()
        shutil.copyfile(SETUP_SCRIPT, self.repo / "scripts" / "setup.sh")
        self.tools = self.base / "tools"
        self.tools.mkdir()
        for name in ("python", "node", "npm"):
            path = self.tools / name
            path.write_text(STUB.format(python=sys.executable))
            path.chmod(0o755)
        self.log = self.base / "commands.jsonl"
        self.env = {
            **os.environ,
            "PATH": f"{self.tools}:/usr/bin:/bin",
            "PYTHON": str(self.tools / "python"),
            "SETUP_TEST_LOG": str(self.log),
        }

    def run_setup(self):
        return subprocess.run(
            ["/bin/bash", str(self.repo / "scripts" / "setup.sh")],
            cwd=self.base,
            env=self.env,
            capture_output=True,
            text=True,
            timeout=10,
        )

    def commands(self):
        if not self.log.exists():
            return []
        return [json.loads(line) for line in self.log.read_text().splitlines()]

    def test_setup_from_another_directory_installs_without_seeding(self):
        self.env["NODE_ENV"] = "production"
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        commands = self.commands()
        self.assertTrue(all(c["cwd"] == str(self.repo) for c in commands))
        self.assertIn(
            ["-m", "pip", "install", "-r", "backend/requirements.txt",
             "-r", "backend/requirements-dev.txt"],
            [c["args"] for c in commands],
        )
        self.assertIn(["-m", "pip", "check"], [c["args"] for c in commands])
        self.assertEqual(
            [c["args"] for c in commands if c["command"] == "npm"],
            [["--prefix", "frontend", "ci", "--include=dev"]],
        )
        self.assertFalse(any("app.utils.seed_data" in c["args"] for c in commands))
        self.assertIn("No servers were started", result.stdout)

    def test_rerun_reuses_matching_venv(self):
        self.assertEqual(self.run_setup().returncode, 0)
        result = self.run_setup()
        self.assertEqual(result.returncode, 0, result.stderr)
        creations = [c for c in self.commands() if c["args"][:2] == ["-m", "venv"]]
        self.assertEqual(len(creations), 1)

    def test_backend_install_failure_stops_before_frontend(self):
        self.env["SETUP_TEST_FAIL_PIP"] = "1"
        self.assertEqual(self.run_setup().returncode, 7)
        self.assertFalse(any(c["command"] == "npm" for c in self.commands()))

    def test_frontend_install_failure_is_not_reported_as_success(self):
        self.env["SETUP_TEST_FAIL_NPM"] = "1"
        result = self.run_setup()
        self.assertEqual(result.returncode, 9)
        self.assertNotIn("Setup complete.", result.stdout)

    def test_node_preflight_failure_stops_before_venv_creation(self):
        self.env["SETUP_TEST_FAIL_NODE"] = "1"
        self.assertEqual(self.run_setup().returncode, 8)
        self.assertFalse((self.repo / "backend" / "venv").exists())

    def test_missing_python_fails_without_creating_venv(self):
        self.env["PYTHON"] = str(self.tools / "missing-python")
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("is required", result.stderr)
        self.assertFalse((self.repo / "backend" / "venv").exists())

    def test_incomplete_venv_is_preserved(self):
        venv = self.repo / "backend" / "venv"
        venv.mkdir()
        marker = venv / "keep.txt"
        marker.write_text("existing work")
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("incomplete", result.stderr)
        self.assertEqual(marker.read_text(), "existing work")
        self.assertFalse(any(c["command"] == "npm" for c in self.commands()))

    def test_mismatched_venv_is_preserved(self):
        self.assertEqual(self.run_setup().returncode, 0)
        self.env["SETUP_TEST_VENV_VERSION"] = "0.0"
        result = self.run_setup()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("but setup selected", result.stderr)
        self.assertTrue((self.repo / "backend" / "venv" / "bin" / "python").exists())


if __name__ == "__main__":
    unittest.main()

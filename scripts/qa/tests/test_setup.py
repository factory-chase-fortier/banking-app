import copy
import importlib.util
import json
import os
from pathlib import Path
import signal
import socket
import sys
import tempfile
import unittest
from unittest import mock
import urllib.error
import urllib.request
import uuid

import yaml

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "scripts/qa"))
from serve import Runtime
from scope import affected_apps


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts/qa" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


runner = load("qa_runner", "run.py")
uploader = load("qa_uploader", "upload.py")


class ConfigurationTests(unittest.TestCase):
    def test_json_yaml_and_skill_frontmatter(self):
        settings = json.loads((ROOT / ".factory/settings.json").read_text())
        self.assertTrue(settings["enabledPlugins"]["droid-control@factory-plugins"])
        for path in [
            ROOT / ".factory/skills/qa/config.yaml",
            ROOT / ".factory/skills/qa/.install-progress.yaml",
            ROOT / ".github/workflows/qa.yml",
        ]:
            self.assertIsInstance(yaml.safe_load(path.read_text()), dict)
        for name in ("qa", "qa-web", "qa-backend"):
            body = (ROOT / f".factory/skills/{name}/SKILL.md").read_text()
            self.assertEqual(yaml.safe_load(body.split("---", 2)[1])["name"], name)

    def test_runtime_evidence_toggles_and_scope(self):
        workflow = yaml.safe_load((ROOT / ".github/workflows/qa.yml").read_text())
        step = next(s for s in workflow["jobs"]["qa"]["steps"] if s.get("id") == "options")
        source = step["run"].split("python - <<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        original = yaml.safe_load((ROOT / ".factory/skills/qa/config.yaml").read_text())
        for changed in ("frontend/src/App.tsx\n", "backend/app/main.py\n", "docs/api.md\n"):
            for video in (False, True):
                for compose in (False, True):
                    config = copy.deepcopy(original)
                    config["video_evidence"] = video
                    config["droid_control"]["compose"] = compose
                    with tempfile.TemporaryDirectory() as directory:
                        output = Path(directory) / "outputs"
                        with mock.patch.dict(os.environ, {
                            "GITHUB_OUTPUT": str(output), "QA_BASE_SHA": "a" * 40,
                            "QA_HEAD_SHA": "b" * 40,
                        }), mock.patch("pathlib.Path.read_text", return_value=yaml.safe_dump(config)), \
                                mock.patch("subprocess.check_output", return_value=changed):
                            exec(compile(source, "<workflow options>", "exec"), {})
                        values = dict(line.split("=", 1) for line in output.read_text().splitlines())
                        expected = changed.startswith("frontend/") and video and compose
                        self.assertEqual(values["compose"], str(expected).lower())
                        self.assertEqual(values["web"], str(changed.startswith("frontend/")).lower())
                        self.assertEqual(values["node"], config["runtime"]["node"])
                        self.assertEqual(values["npm"], config["runtime"]["npm"])

    def test_scope_and_workflow_follow_configured_patterns(self):
        config = yaml.safe_load((ROOT / ".factory/skills/qa/config.yaml").read_text())
        config["apps"]["web"]["path_patterns"] = ["alternate/ui/**"]
        config["apps"]["backend"]["path_patterns"] = ["alternate/api/**"]
        self.assertEqual(affected_apps(config, ["alternate/ui/view.tsx"]), {"web"})
        self.assertEqual(affected_apps(config, ["alternate/api/main.py"]), {"backend"})
        self.assertEqual(affected_apps(config, ["frontend/old.tsx", "docs/api.md"]), set())
        workflow = yaml.safe_load((ROOT / ".github/workflows/qa.yml").read_text())
        step = next(s for s in workflow["jobs"]["qa"]["steps"] if s.get("id") == "options")
        source = step["run"].split("python - <<'PY'\n", 1)[1].rsplit("\nPY", 1)[0]
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "outputs"
            with mock.patch.dict(os.environ, {
                "GITHUB_OUTPUT": str(output), "QA_BASE_SHA": "a" * 40, "QA_HEAD_SHA": "b" * 40,
            }), mock.patch("pathlib.Path.read_text", return_value=yaml.safe_dump(config)), \
                    mock.patch("subprocess.check_output", return_value="alternate/ui/view.tsx\n"):
                exec(compile(source, "<workflow options>", "exec"), {})
            values = dict(line.split("=", 1) for line in output.read_text().splitlines())
            self.assertEqual(values["web"], "true")

    def test_outcome_comes_from_functional_rows_not_legend(self):
        header = "## QA Report\n| # | Test Case | App | Persona | Result | Notes |\n"
        row = "| 1 | Example | web | demo_analyst | :white_check_mark: PASS | observed |\n"
        self.assertTrue(runner.report_succeeded(header + row + "Result values: :x: FAIL"))
        for label in (":x: FAIL", ":no_entry: BLOCKED", ":warning: FLAKY", ":grey_question: INCONCLUSIVE"):
            self.assertFalse(runner.report_succeeded(header + row.replace(":white_check_mark: PASS", label)))
        self.assertFalse(runner.report_succeeded(header))
        escaped = row.replace("Example", r"HELD \| ESCALATED filter")
        self.assertTrue(runner.report_succeeded(header + escaped))

    def test_diagnostics_redact_credential_values(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "raw.txt"
            destination = Path(directory) / "evidence/droid.log"
            source.write_text("Error using synthetic-token and synthetic-key")
            runner.sanitize_diagnostics(source, destination, {
                "QA_EVIDENCE_TOKEN": "synthetic-token", "FACTORY_API_KEY": "synthetic-key",
            })
            self.assertEqual(destination.read_text(), "Error using [REDACTED] and [REDACTED]")

    def test_previous_report_cannot_satisfy_a_new_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "qa-results").mkdir()
            report = root / "qa-results/report.md"
            report.write_text("| 1 | Old | web | analyst | :white_check_mark: PASS | old |\n")
            updates = root / "qa-results/skill-updates.json"
            updates.write_text("[]")
            config = root / ".factory/skills/qa/config.yaml"
            config.parent.mkdir(parents=True)
            config.write_text(yaml.safe_dump(yaml.safe_load(
                (ROOT / ".factory/skills/qa/config.yaml").read_text(),
            )))
            child = mock.Mock()
            child.wait.return_value = 0
            child.poll.return_value = 0
            with mock.patch.object(runner, "ROOT", root), \
                    mock.patch.object(runner, "Runtime") as runtime, \
                    mock.patch.object(runner.subprocess, "Popen", return_value=child), \
                    mock.patch.object(runner.subprocess, "check_output", side_effect=["b" * 40, "frontend/src/App.tsx\n"]), \
                    mock.patch.dict(os.environ, {"QA_BASE_SHA": "a" * 40, "QA_HEAD_SHA": "b" * 40}):
                with self.assertRaisesRegex(RuntimeError, "no QA report"):
                    runner.main()
                runtime.assert_called_once()
            self.assertFalse(report.exists())
            self.assertFalse(updates.exists())

    def test_termination_handler_is_installed_before_runtime_start(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            config = root / ".factory/skills/qa/config.yaml"
            config.parent.mkdir(parents=True)
            config.write_text(yaml.safe_dump(yaml.safe_load(
                (ROOT / ".factory/skills/qa/config.yaml").read_text(),
            )))
            previous = signal.getsignal(signal.SIGTERM)
            def cancel_startup():
                self.assertNotEqual(signal.getsignal(signal.SIGTERM), previous)
                signal.raise_signal(signal.SIGTERM)
            with mock.patch.object(runner, "ROOT", root), \
                    mock.patch.object(runner, "Runtime") as runtime, \
                    mock.patch.object(runner.subprocess, "check_output", side_effect=["b" * 40, "backend/app/main.py\n"]), \
                    mock.patch.dict(os.environ, {"QA_BASE_SHA": "a" * 40, "QA_HEAD_SHA": "b" * 40}):
                runtime.return_value.__enter__.side_effect = cancel_startup
                with self.assertRaises(SystemExit) as result:
                    runner.main()
                self.assertEqual(result.exception.code, 143)
            self.assertEqual(signal.getsignal(signal.SIGTERM), previous)

    def test_uploader_refuses_non_evidence_before_network(self):
        with mock.patch("urllib.request.build_opener") as network:
            with self.assertRaises(ValueError):
                uploader.upload(ROOT / "README.md")
            network.assert_not_called()

    def test_invalid_run_id_rejected(self):
        with self.assertRaises(ValueError):
            Runtime("../outside")


class RuntimeTests(unittest.TestCase):
    def request(self, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(
            "http://localhost:8000" + path, data=data,
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=5) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as error:
            return error.code, json.load(error)

    def test_populated_api_and_owned_cleanup(self):
        run_id = "installer-api-" + uuid.uuid4().hex[:12]
        with Runtime(run_id, web=False) as runtime:
            directory = runtime.directory
            processes = list(runtime.processes)
            self.assertEqual(len(processes), 1)
            manifest = json.loads(runtime.manifest.read_text())
            self.assertIsNone(manifest["web_url"])
            self.assertTrue(manifest["database_isolated"])
            self.assertEqual(manifest["helper_pid"], os.getpid())
            status, records = self.request("/api/v1/transactions?limit=50")
            self.assertEqual(status, 200)
            self.assertEqual((records["total"], len(records["transactions"])), (60, 50))
            _, last = self.request("/api/v1/transactions?offset=50&limit=50")
            self.assertEqual(len(last["transactions"]), 10)
            for account in range(5):
                _, subset = self.request(f"/api/v1/transactions?account_number=QA-ACCOUNT-{account:04d}")
                self.assertEqual(subset["total"], 12)
            _, history = self.request("/api/v1/transactions/TXN-QA-000/history")
            self.assertEqual(history["stats"]["transaction_count"], 12)
            self.assertEqual(history["stats"]["average_amount"], "105.50")
            _, stats = self.request("/api/v1/stats/dashboard")
            self.assertEqual(stats["held_count"], 12)
            self.assertEqual(stats["approved_today"], 12)
            self.assertEqual(stats["rejected_today"], 12)
            self.assertEqual(stats["transactions_by_risk"], {"LOW": 24, "MEDIUM": 12, "HIGH": 24})
            invalid, _ = self.request("/api/v1/transactions/TXN-QA-000/review", {
                "decision": "APPROVED", "notes": "", "reviewed_by": "QA Analyst",
            })
            self.assertEqual(invalid, 422)
            _, unchanged = self.request("/api/v1/transactions/TXN-QA-000")
            self.assertEqual(unchanged["status"], "HELD")
            accepted, reviewed = self.request("/api/v1/transactions/TXN-QA-000/review", {
                "decision": "APPROVED", "notes": "Synthetic QA decision", "reviewed_by": "QA Analyst",
            })
            self.assertEqual(accepted, 200)
            self.assertEqual(reviewed["status"], "APPROVED")
            _, updated_stats = self.request("/api/v1/stats/dashboard")
            self.assertEqual(updated_stats["held_count"], 11)
            self.assertEqual(updated_stats["approved_today"], 13)
            self.assertEqual(self.request("/api/v1/transactions/QA-MISSING")[0], 404)
            self.assertEqual(self.request("/api/v1/transactions?limit=0")[0], 422)
        self.assertFalse(directory.exists())
        self.assertTrue(all(process.poll() is not None for process in processes))

    def test_empty_database_is_fresh_on_repeated_runs(self):
        for _ in range(2):
            with Runtime("installer-empty-" + uuid.uuid4().hex[:12], dataset="empty", web=False) as runtime:
                directory = runtime.directory
                _, response = self.request("/api/v1/transactions")
                self.assertEqual(response["total"], 0)
            self.assertFalse(directory.exists())

    def test_interrupted_readiness_cleans_process_and_database(self):
        runtime = Runtime("installer-interrupted-" + uuid.uuid4().hex[:12], web=False)
        with mock.patch("serve.urllib.request.urlopen", side_effect=SystemExit(143)):
            with self.assertRaises(SystemExit):
                with runtime:
                    self.fail("Readiness interruption must propagate")
        self.assertIsNone(runtime.directory)
        self.assertTrue(all(process.poll() is not None for process in runtime.processes))

    def test_occupied_port_is_not_reused_or_killed(self):
        with socket.socket() as owner:
            owner.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            owner.bind(("127.0.0.1", 8000))
            owner.listen()
            runtime = Runtime("installer-occupied-" + uuid.uuid4().hex[:12], web=False)
            with self.assertRaisesRegex(RuntimeError, "port 8000 unavailable"):
                with runtime:
                    self.fail("An occupied port must block startup")
            self.assertIsNone(runtime.directory)
            self.assertGreaterEqual(owner.fileno(), 0)


if __name__ == "__main__":
    unittest.main()

"""Noninteractive QA entry point; no tests, lint, or application changes."""

import os
import re
import signal
import subprocess
import sys
import uuid

import yaml

from serve import ROOT, Runtime
from scope import affected_apps


def report_succeeded(body):
    results = []
    for line in body.splitlines():
        cells = [cell.strip() for cell in re.split(r"(?<!\\)\|", line.strip().strip("|"))]
        if line.startswith("|") and len(cells) >= 6 and cells[0].isdigit():
            results.append(cells[4])
    return bool(results) and all(value == ":white_check_mark: PASS" for value in results)


def sanitize_diagnostics(source, destination, env):
    if not source.exists():
        return
    body = source.read_text(errors="replace")
    for key, value in env.items():
        if value and key.upper().endswith(("_TOKEN", "_KEY", "_PASSWORD", "_SECRET")):
            body = body.replace(value, "[REDACTED]")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(body[-100000:])


def main():
    report = ROOT / "qa-results/report.md"
    report.parent.mkdir(exist_ok=True)
    # These are generated latest-run outputs, not checked-in or user input files.
    report.unlink(missing_ok=True)
    (ROOT / "qa-results/skill-updates.json").unlink(missing_ok=True)
    (ROOT / "qa-output.txt").unlink(missing_ok=True)
    base, head = os.environ["QA_BASE_SHA"], os.environ["QA_HEAD_SHA"]
    actual = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    if actual != head:
        raise RuntimeError("Checkout does not match the requested QA commit")
    changed = subprocess.check_output(
        ["git", "diff", "--name-only", f"{base}...{head}"], cwd=ROOT, text=True,
    ).splitlines()
    config = yaml.safe_load((ROOT / ".factory/skills/qa/config.yaml").read_text())
    apps = affected_apps(config, changed)
    if not apps:
        report.write_text(
            "## QA Report\n\n| # | Test Case | App | Persona | Result | Notes |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 1 | Diff applicability | — | — | :grey_question: INCONCLUSIVE | "
            "No app code changed -- QA not applicable for this diff. |\n"
        )
        return 0
    if config["default_target"] != "local":
        raise RuntimeError("CI requires the isolated local branch target")
    run_id = os.environ.get("RUN_ID", uuid.uuid4().hex)
    env = os.environ.copy()
    env.update({"CI": "true", "RUN_ID": run_id})
    prompt = (
        "You are running in a non-interactive CI environment. There is NO human available. "
        "Do NOT use AskUser, wait for confirmations, or pause for input. Run the qa skill. "
        "QA_BASE_SHA and QA_HEAD_SHA identify the exact diff. The isolated local app is "
        "already running; read qa-results/$RUN_ID/runtime.json. Never change app code, "
        "run unit/lint/typecheck suites, commit, push, merge, or post comments. "
        "Write the final report to qa-results/report.md. Read video_evidence and "
        "droid_control.compose from config at runtime, route interactive flows through "
        "Droid Control Capture/Verify, upload verified evidence only when enabled, and "
        "run Compose per enabled configuration. Write learned skill updates as JSON "
        "only when configured; a separate workflow job publishes them."
        " QA_EVIDENCE_SETUP lists evidence preparation outcomes. A failed evidence-only "
        "setup is a reporting limitation, not permission to skip functional tests."
    )
    child = None

    def terminate(*_):
        raise SystemExit(143)

    previous = signal.signal(signal.SIGTERM, terminate)
    try:
        with Runtime(
            run_id, config["runtime"].get("dataset", "populated"),
            web="web" in apps,
        ):
            with (ROOT / "qa-output.txt").open("w") as log:
                child = subprocess.Popen(
                    ["droid", "exec", "--auto", "high", prompt],
                    cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                )
                code = child.wait()
    finally:
        signal.signal(signal.SIGTERM, previous)
        if child is not None and child.poll() is None:
            child.terminate()
            try:
                child.wait(timeout=15)
            except subprocess.TimeoutExpired:
                child.kill()
                child.wait()
        sanitize_diagnostics(
            ROOT / "qa-output.txt", ROOT / "qa-results" / run_id / "droid.log", env,
        )
    if not report.exists():
        raise RuntimeError("Droid produced no QA report; inspect the private job log")
    # Functional FAIL/BLOCKED/FLAKY is visible as a failed (but optional) check.
    body = report.read_text()
    print(f"Droid exited {code}; functional report complete: {report_succeeded(body)}", flush=True)
    return code if code else (0 if report_succeeded(body) else 1)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as error:
        report = ROOT / "qa-results/report.md"
        report.parent.mkdir(exist_ok=True)
        report.write_text(
            "## QA Report\n\n| # | Test Case | App | Persona | Result | Notes |\n"
            "| --- | --- | --- | --- | --- | --- |\n"
            "| 1 | Branch functional verification | affected apps | demo_analyst | "
            ":no_entry: BLOCKED | QA could not complete. Inspect the workflow log and "
            "run-scoped service logs; do not treat this as PASS. |\n"
        )
        print(f"QA blocked: {type(error).__name__}: {error}", file=sys.stderr)
        sys.exit(1)

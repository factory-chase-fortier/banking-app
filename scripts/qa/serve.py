"""Own a fresh synthetic database and localhost services for exactly one QA run."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]


class Runtime:
    def __init__(self, run_id, dataset="populated", web=True):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,80}", run_id):
            raise ValueError("Invalid run ID")
        self.run_id = run_id
        self.dataset = dataset
        self.web = web
        self.directory = None
        self.processes = []
        self.logs = []
        self.output = ROOT / "qa-results" / run_id
        self.manifest = self.output / "runtime.json"

    def __enter__(self):
        try:
            self.start()
            return self
        except BaseException:
            self.close()
            raise

    def start(self):
        # Never mistake an existing demo server for this branch's QA server.
        for port in ((8000, 5173) if self.web else (8000,)):
            for family, address in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
                try:
                    with socket.socket(family) as probe:
                        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                        probe.bind((address, port))
                except OSError as error:
                    raise RuntimeError(f"QA port {port} unavailable; do not kill its owner") from error
        if self.output.exists():
            raise RuntimeError("Run output already exists; choose a fresh run ID")
        self.output.mkdir(parents=True)
        self.directory = Path(tempfile.mkdtemp(prefix="banking-qa-")).resolve()
        env = {
            key: os.environ[key] for key in ("PATH", "HOME", "LANG", "SYSTEMROOT", "TMPDIR")
            if key in os.environ
        }
        env.update({
            "TZ": "UTC", "PYTHONUNBUFFERED": "1",
            "DATABASE_URL": f"sqlite:///{self.directory / 'qa.db'}",
            "QA_RUNTIME_DIR": str(self.directory), "QA_DATASET": self.dataset,
        })
        python = ROOT / "backend/venv/bin/python"
        fixture = subprocess.run(
            [str(python), str(ROOT / "scripts/qa/fixtures.py")],
            cwd=ROOT, env=env, text=True, capture_output=True, check=True,
        )
        inputs = json.loads(fixture.stdout)
        commands = [
            [str(python), "-m", "uvicorn", "app.main:app", "--app-dir", "backend",
             "--host", "localhost", "--port", "8000"],
            ["npm", "--prefix", "frontend", "run", "dev", "--",
             "--host", "localhost", "--port", "5173", "--strictPort"],
        ]
        if not self.web:
            commands = commands[:1]
        for name, command in zip(("backend", "frontend"), commands):
            log = (self.output / f"{name}.log").open("w")
            self.logs.append(log)
            self.processes.append(subprocess.Popen(
                command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                start_new_session=True,
            ))
        urls = ["http://localhost:8000/health"]
        if self.web:
            urls.append("http://localhost:5173")
        for url in urls:
            deadline = time.monotonic() + 60
            while True:
                if any(p.poll() is not None for p in self.processes):
                    raise RuntimeError("QA service exited during startup; inspect run-scoped service logs")
                try:
                    with urllib.request.urlopen(url, timeout=1) as response:
                        if response.status == 200:
                            break
                except (urllib.error.URLError, TimeoutError):
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError(f"QA readiness timed out for {url}")
                time.sleep(0.25)
        self.manifest.write_text(json.dumps({
            "run_id": self.run_id, "web_url": "http://localhost:5173" if self.web else None,
            "helper_pid": os.getpid(),
            "api_url": "http://localhost:8000", "database_isolated": True,
            "timezone": "UTC", "fixture": inputs,
        }, indent=2) + "\n")
        print(f"QA runtime ready: {self.manifest.relative_to(ROOT)}", flush=True)

    def close(self):
        for process in reversed(self.processes):
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except ProcessLookupError:
                continue
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait(timeout=5)
        for log in self.logs:
            log.close()
        if self.directory:
            shutil.rmtree(self.directory)
            self.directory = None

    def __exit__(self, *_):
        self.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--dataset", choices=("populated", "empty"), default="populated")
    parser.add_argument("--api-only", action="store_true")
    args = parser.parse_args()
    stop = threading.Event()

    def terminate(*_):
        raise SystemExit(143)

    signal.signal(signal.SIGTERM, terminate)
    signal.signal(signal.SIGINT, terminate)
    with Runtime(args.run_id, args.dataset, web=not args.api_only) as runtime:
        while not stop.wait(1):
            if any(p.poll() is not None for p in runtime.processes):
                raise RuntimeError("A QA service exited unexpectedly")


if __name__ == "__main__":
    main()

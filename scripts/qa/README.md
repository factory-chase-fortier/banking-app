# Banking QA setup

## What this installs

- `.factory/skills/qa/SKILL.md`: functional-only, diff-scoped orchestration.
- `.factory/skills/qa/config.yaml`: environments, persona, app mapping, evidence
  switches, cleanup, and failure-learning configuration.
- `.factory/skills/qa/REPORT-TEMPLATE.md`: concise functional results and evidence.
- `.factory/skills/qa/.install-progress.yaml`: saved setup answers.
- `.factory/skills/qa-web/SKILL.md`: browser flow menu.
- `.factory/skills/qa-backend/SKILL.md`: HTTP flow menu.
- `.factory/settings.json`: official project-scoped Droid Control dependency.
- `.github/workflows/qa.yml`: optional same-repository PR QA, one updating report
  comment, 14-day evidence artifacts, and scoped draft learning PRs.
- `scripts/qa/{serve,fixtures,run,scope,upload}.py`, `learning.cjs`, and `requirements.txt`:
  isolated startup/cleanup, known synthetic inputs, CI entry point,
  shared config-based app selection, evidence uploads, validated draft failure-catalog
  proposals, and YAML parsing.
- `scripts/qa/tests/`: setup regression checks, not part of functional QA runs.

Existing CI and code-review workflows are not replaced or weakened.

## Run on demand

Invoke `/qa` from this repository and specify a diff, or explicitly request a full
local smoke test. These files can also run on a fresh machine from `cf-demos`;
that Environment is compute, not a hosted application URL. No shared Environment
or Agent Profile is changed by this installation.

Use Python from `.python-version` and the exact Node/npm pins from QA config.
Install app dependencies with `bash scripts/setup.sh` and helper dependencies with
`backend/venv/bin/python -m pip install -r scripts/qa/requirements.txt`.
Read `runtime.node` and `runtime.npm` into `QA_NODE` and `QA_NPM`. If Node is not selected, use
`npm exec --yes --package="node@$QA_NODE" --package="npm@$QA_NPM" -- <command>`
for setup and for launching the QA helper (so its frontend process inherits Node).
The QA-specific exact Node pin refines the existing `.nvmrc` major-version baseline.

The helper starts real services on localhost:5173 and localhost:8000 with a fresh
temporary SQLite database. Backend-only QA uses `--api-only`. Occupied ports block
startup; existing app processes/databases are never reused, stopped, or reset.
Populated synthetic inputs provide 60 rows, 12 per status and 12 per account.
Use `--dataset empty` for an explicitly relevant empty-database test.
Stop `helper_pid` from the run's runtime manifest gracefully; npm-exec's launcher
PID can differ. The helper removes only its run-owned database.
Do not upload databases. All financial actions here affect synthetic data only.

## Activate PR QA

Commit the generated files, open/review a setup PR, and merge it. Thereafter the
workflow runs on non-draft same-repository PRs and updates. Fork PRs do not get
secrets. A manual run on the default branch requires an open eligible PR number.
The workflow tests the exact resolved PR head and ignores reports/learning from
outdated heads. It never merges or deploys.

Required repository secrets:

| Secret | Purpose | Where to obtain it |
| --- | --- | --- |
| `FACTORY_API_KEY` | Authenticate headless Droid | Factory account API Keys settings; an existing review key can be reused if its scope/ownership is appropriate. |
| `QA_EVIDENCE_TOKEN` | Upload inline media | A machine/bot account's **classic** GitHub PAT with `repo` scope; authorize SSO if required. Fine-grained PATs and Actions/App tokens do not work for this endpoint. |

Add these at
<https://github.com/factory-chase-fortier/banking-app/settings/secrets/actions>.
Never put their values in this repository or chat.
`GITHUB_TOKEN` is supplied automatically by Actions, not a secret to create.
There are no app-auth secrets, external payment keys, or test-account credentials.

Inline uploads use an undocumented GitHub endpoint. If missing or unavailable,
QA retains text and downloadable artifacts instead. The sticky report uses
`GITHUB_TOKEN`, not the media PAT. Only the separate learning job has contents
write permission; the QA job cannot push through a persisted checkout credential.
Enable GitHub Actions' **Allow GitHub Actions to create and approve pull requests**
repository setting if draft learning PR creation is disabled. QA creates drafts
only; it does not approve or merge them.

The QA check is informational because it is not added to required branch checks.
FAIL, BLOCKED, or FLAKY functional results still produce a failed check; nothing
turns a failure green. Do not mark QA required until first real runs are reliable.
Existing baseline lint/coverage/security issues belong to existing CI, not QA.

## Evidence and learning controls

Read `video_evidence` and `droid_control.compose` from QA config at runtime.
Changing `droid_control.compose` is sufficient to enable/disable editing on the
next run, without reinstalling. The workflow gates renderer setup from these
values. The installed Compose atom owns its backend dependencies (the verified
plugin uses fframes/Rust, clang/libclang, libx264, ffmpeg/ffprobe; older versions
may use locked Remotion dependencies). No terminal app or cast renderer is needed.
Only Factory branding is used; there is no configurable preset.

With `failure_learning: open_pr`, new environment insights become a draft PR
targeting the tested PR branch, not main. Only Known Failure Modes in the two
app QA skills may change. The original branch is untouched; review every proposed
edit before merging it. Stale runs, duplicate proposals, invalid paths/sections,
and oversized updates are rejected. `suggest_in_report` disables the publishing
job. Switching to auto-commit requires regenerating the workflow.
Optional evidence-tool installation failures do not skip functional QA; reports
record the limitation and keep available text/raw evidence. A sanitized, capped
`droid.log` in the evidence artifact preserves headless diagnostics.

Generated QA/CI/helper-only changes do not exercise app flows: their correct
functional QA result is INCONCLUSIVE/not applicable. Run an explicit smoke test
or a real app-changing PR to validate actual interactions.

## Validate this setup

These are installer regression checks, not flows the QA agent should run:
They stay separate from the existing app CI suite because they need the QA parser
dependency and exercise the disposable runtime.

Review note (P2): this deliberately differs from the sibling `scripts/tests`
placement so existing app CI discovery and dependencies stay unchanged.

```bash
backend/venv/bin/python -m unittest discover -s scripts/qa/tests -p 'test_*.py' -v
node --test scripts/qa/tests/*.test.cjs
```

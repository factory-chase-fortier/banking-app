---
name: qa-backend
description: >
  Functional HTTP QA for the banking FastAPI service: transaction creation and
  fraud outcomes, filtering/pagination, history, review decisions, stats, and errors.
---

# Banking API QA

## Target and setup

Read `.factory/skills/qa/config.yaml`. Only test the checked-out branch at
`http://localhost:8000`. CI's `scripts/qa/run.py` owns the required services and the
disposable database. For on-demand runs follow the orchestrator and start
`python3 scripts/qa/serve.py --run-id "$RUN_ID" --api-only` as a managed background
process when only backend code changed.
The helper owns the exact backend command and its isolated environment; do not
start the service independently.
Read this run's runtime manifest and probe `/health`. Do not reuse existing port
owners, use remote fallback URLs, or open any supplied database.

Use real HTTP requests through curl or Python's HTTP client. Save HTTP status and
meaningful response excerpts under `qa-results/$RUN_ID/`. This API-only module does
not require browser/Droid Control preflights. No unit suites or static checks.

## Persona and credentials

`demo_analyst` is unauthenticated. No API keys, login accounts, or auth secrets
exist; `reviewed_by` is arbitrary required metadata, not an authenticated user.
Only the helper's temporary SQLite data may be created/reviewed. Never contact
external banks or shared/production data stores.

## Flow menu

### Creation and observable fraud decisions
POST `/api/v1/transactions` with a full synthetic payload matching the checked-in
TransactionCreate schema. Expect 201, a generated ID, persisted fields, risk flags,
score, risk level, and status; retrieve the ID to verify persistence.
For a stable independent baseline use a unique new US account, amount 100,
timestamp at noon (naive ISO time), and no history: no rules should trigger,
score 0, LOW/CLEARED. Independently derive additional changed-rule cases from
the acceptance criterion and actual documented rule boundaries. Never copy a
service result into the expected value. If only a bug report defines the expected
behavior, use that rather than blessing current implementation.

### Filter, pagination, and boundaries
GET `/api/v1/transactions`: untouched populated fixture total is 60. With
`limit=50&offset=0` expect 50, with offset 50 expect 10, and beyond total expect 0
while total remains 60. Add this run's API-created records to expected totals.
Exercise only diff-relevant account substring, merchant, status, risk, date, and
amount filters; verify returned records satisfy their intersection and descending
timestamp ordering. Zero-valued numeric boundaries must be tested when relevant;
do not assume zero is equivalent to an absent filter.
No-match searches return 200 and empty transactions. Limits 0/501, negative offset,
invalid enums, and malformed dates should return validation errors (normally 422).

### Detail and history
Fetch a known ID and its `/history`. Confirm account identity, same-account
contextual records within ±7 days, latest ten overall, and independently computed
count/average over fixture amounts. Unknown ID must return 404 for detail/history.
Distinguish a missing ID from a known ID with sparse history.

### Review persistence and validation
POST `/{id}/review` for distinct synthetic HELD records with APPROVED, REJECTED,
and ESCALATED decisions, nonempty notes, and synthetic reviewed_by. Expect 200,
correct persisted decision/metadata/timestamps, and expected subsequent list/stats
changes. Record the initial state before each mutation and retrieve afterward.
For relevant negative cases test missing/empty notes/name (422), an unknown enum
(422), a valid but disallowed CLEARED decision (400), and unknown ID (404).
Verify rejected requests leave the original record unchanged.
Repeated-review state rules are not documented or enforced as held-only here;
if a PR changes them, derive the expected contract from its requirement. Never
invent an existing authorization or state-transition guard to make a test pass.

### Dashboard
GET `/api/v1/stats/dashboard`. For the untouched populated fixture:
held_count 12, escalated_count 12, approved_today 12, rejected_today 12;
risk totals LOW 24, MEDIUM 12, HIGH 24. These are fixture input facts, not values
learned by querying the implementation. Adjust expectations for recorded changes
and check the UTC day before asserting today's counts. Independently compute
changed averages from fixture inputs if that behavior is in scope.

## Results and cleanup

At least half the cases must test the actual diff; include a related negative or
boundary case. Never silently skip a flow: report BLOCKED, attempted action, and
remediation, then continue independent cases. Preserve concise response evidence
for PASS and FAIL, never secrets or whole databases. The helper handles teardown;
terminate only this run's manifest `helper_pid` when running on demand.

## Known Failure Modes

- DATABASE_URL is read when app modules import. It must point at the run-owned
  absolute SQLite path before startup; changing it afterward does not isolate data.
- Datetimes in this app/database are naive. Use explicit synthetic naive ISO input
  timestamps for normal flows; timezone-bearing edge cases need their own expected contract.
- Decimal amounts serialize as JSON strings. Compare Decimal values, not JSON types
  guessed from frontend TypeScript.
- The ordinary seeder is random and uses the running API. Do not use it as an
  assertion oracle or run it against an unknown server.
- Health only proves process readiness. A 200 `/health` is not a passing transaction
  or review case.

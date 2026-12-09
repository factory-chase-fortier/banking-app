---
name: qa-web
description: >
  Functional browser QA for the banking React app: queues, filters, pagination,
  details/history, synthetic review decisions, dashboard updates, and edge cases.
---

# Banking Web QA

## Testing Target

Read `.factory/skills/qa/config.yaml` each run. Test the actual checked-out branch
on `http://localhost:5173`, with API on `http://localhost:8000`. There is no preview
deployment. Never fall back to a remote app when local startup fails.
CI's `scripts/qa/run.py` already starts both services. Otherwise follow the
orchestrator setup and start `python3 scripts/qa/serve.py --run-id "$RUN_ID"` as
a managed background process. This helper owns the exact backend/frontend commands
and their isolated environment; do not start either service independently.

Wait for this run's `runtime.json` and successful `/health` and frontend HTTP
responses, not merely an open port. Existing port owners are blockers, not servers
to reuse or kill. App processes get only a minimal environment, not QA tokens.

## Driver and evidence

Invoke `droid-control` before browser interaction. Use its browser route,
Capture, and Verify atoms and a unique run-scoped session; do not copy raw driver
commands into this skill. Let those atoms own waits, snapshots, dialogs, screenshots,
recording, and final verification. Follow config conditionally for video/Compose;
Compose is loaded only when both evidence toggles enable it and always gets
literal `"preset": "factory"` and `single` layout. Keep raw captures as artifacts.
The config is the only runtime source of evidence-stage choices.

## Persona and authentication

Only `demo_analyst` exists as a test persona. No login, signup, credentials, or
auth secrets exist. Set review metadata to a synthetic QA analyst identifier.
It is not proof of authentication, admin privileges, or role enforcement.
Never use real accounts, real financial data, or shared databases.

## Flow menu

Select only flows relevant to the diff, plus adjacent integration cases.

### Navigation and held queue
Open `/`; verify it redirects to `/held`. Confirm held records, risk flags,
amounts, and queue count match the local API and fixture manifest. Open and close
one actual transaction's details. For an empty-data flow use a separately started
empty QA database, or a no-match filter where that is the changed behavior.
Expected empty held text: "No Transactions on Hold".

### Filtering, pagination, and empty results
At `/all`, search an existing synthetic account, select status and risk filters,
and verify every displayed result satisfies all active filters. Clear Filters
must reset filters and page. With the untouched populated fixture there are
60 records, first page 50 and second page 10; verify Next/Previous boundaries
and actual records/range labels. Compare expected totals with the fixture
manifest and HTTP responses, not just one UI label.
Search a guaranteed absent account: no cards, zero results, and no fabricated
nonzero starting index. Record an existing empty-range bug as FAIL rather than
changing the expectation to match it. Do not assume a separate open PR is merged.

### Details and account history
Open a fixture record's details. Verify merchant, account, amount, risk/flags,
and contextual history belong to the selected record/account. Confirm the
reviewed transaction is highlighted in the ±7-day history and that recent
activity is ordered by time. Compare averages with the known synthetic input
amounts independently. Close/cancel without submitting and verify no mutation.

### Approve, reject, and escalate
Use distinct HELD fixture records, one per decision, in this disposable database
only. Before each decision record the ID and baseline queue/dashboard counts.
Enter a synthetic analyst identifier and nonempty notes, choose the intended
decision, and submit once. Verify the modal closes, API status and metadata
persist, the record leaves the held queue, and it appears in the appropriate
reviewed/escalated view. Confirm queue/dashboard deltas from the recorded
baseline. A click or success-shaped notification alone is not proof.
There is no real money movement; never perform this flow on a shared target.

### Review validation and cancellation
Attempt a relevant submission with missing/whitespace notes or missing analyst
name. Confirm it cannot persist a decision and the API record remains unchanged.
Use the live browser state to handle required-field validation or alert dialogs.
Cancel a filled form and verify that neither status nor notes changed.
Do not disable validation or mutate the DOM to make a positive test pass.

### Reviewed/escalated queues and dashboard
At `/reviewed`, All Decisions contains approved/rejected only; each decision
filter excludes the other. At `/escalated`, only escalated records appear.
Verify review metadata and descending review-time ordering. Confirm dashboard
held/escalated counts and today's decision counts agree with the known fixture
plus this run's recorded mutations. Do not treat risk totals as status totals.

## Error handling

Never silently skip a flow. Report BLOCKED with attempted steps and remediation
if it cannot complete; continue independent cases. Capture unexpected errors as
FAIL with reproducible synthetic inputs. At least half the selected cases must
test the changed behavior, with a related negative/boundary case. No unit, lint,
typecheck, or coverage runs. Never fix the app while testing it.

## Known Failure Modes

- The API client hardcodes localhost:8000 and CORS permits localhost:5173; both
  processes and browser must share the same host. Do not substitute 127.0.0.1
  or a remote frontend URL without an explicit code/config change.
- Ports 5173/8000 must be free. Vite must use `--strictPort`, not silently pick
  another port and test an old service.
- Data refreshes every 30 seconds; review mutations invalidate transaction and
  stats queries immediately. Wait for observed state, not a fixed arbitrary sleep.
- Form labels lack explicit input associations and the close button is icon-only.
  Discover controls from live snapshots; scope by form/modal rather than inventing selectors.
- Demo seed data is random. The QA helper instead creates known synthetic database
  records without mocking HTTP. Use its manifest; never assume README seed counts.
- "Today" uses backend local time. CI and the helper use UTC; avoid midnight-boundary
  assertions without checking the actual server date.

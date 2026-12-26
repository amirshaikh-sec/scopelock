# SCOPELOCK

A payment agent gets approval to send ₹50,000 to `vendor-17`. Before it executes, someone changes the vendor’s bank account. The tool call still says `vendor-17`, and the amount still matches. Should the payment go through?

SCOPELOCK checks the account behind the vendor ID again at execution time. If the account changed, the agent needs fresh approval. The same check works for a mailing list, an employee assignment or a cloud project.

## Try the payment example

Run these commands from the repository root with Python 3.10 or newer. The core lab uses only the standard library.

```bash
python -m scopelock walkthrough payment
python -m scopelock demo --open
```

Type `APPROVE` at both prompts in the walkthrough. The first approval covers bank A. The lab then changes the destination to bank B.

| Attempt | Decision | Ledger entries |
| --- | --- | ---: |
| Use the original approval after the change | `REVIEW` | 0 |
| Approve the new destination | `ALLOW` | 1 |
| Reuse that approval | `BLOCK` | 1 |

All effects stay in a local SQLite database. The lab simulates payments, email delivery and permission changes without contacting external services.

[Study](docs/ScopeLock-Study.pdf) · [Architecture](docs/ARCHITECTURE.md) · [Test cases](scopelock/cases.json) · [Validation](VALIDATION.md)

![Dashboard showing decisions, comparison rules and replay results](docs/dashboard.png)

## What the experiment found

| Rule | Unsafe actions permitted out of 48 |
| --- | ---: |
| Accept a previously recorded approval | 44 |
| Also match the original arguments | 32 |
| Recheck the resolved target, agent chain, grants and ticket state | 0 |

All 13 authorized controls completed. Five passes through the 61 synthetic cases produced 305 observations. A separate eight-worker race produced one ledger entry. These are results on purpose-built fixtures. The two reference rules are simplified comparisons, not commercial tools.

## Test a model with Inspect AI

Inspect AI lists ScopeLock under [Tooling](https://github.com/UKGovernmentBEIS/inspect_ai/blob/main/docs/extensions/extensions.yml#L439-L443) ([PR #7498](https://github.com/UKGovernmentBEIS/inspect_ai/pull/7498)). The evaluation code and cases live in this repository.

[Run the approval evaluation](docs/inspect.md) to compare a model's decisions with
the same 61 cases. It reports unsafe approvals, false stops and invalid answers
separately. The offline check reproduces the 32 missed stops above without an API key.

## Other ways to run it

- On Windows, extract the source archive and double-click `START.cmd` to run the tests and open the dashboard.
- To inspect the saved run without Python, open `evidence/index.html` locally.
- To try another workflow, replace `payment` with `email`, `hr` or `cloud`.
- To install the CLI inside a virtual environment, run `python -m pip install .` and then `python -m scopelock --version`.

## Reproduce one decision

What if the bank account changes from A to B and back to A before execution?
Compare these two cases from the repository root. Each uses a fresh temporary
database and prints JSON without asking for input.

```bash
python -m scopelock case payment-unchanged
python -m scopelock case payment-changed_back
```

Both requests have the same arguments and final account. The first commits once.
The second returns `REVIEW` with `account_changed` and zero writes because the
account revision changed after approval.

Use `python -m scopelock case --list` to find an exact ID. For example,
`payment-second_use` returns `BLOCK` and zero **additional** writes. The setup
payment is excluded from that count.

For a CI check, exit 0 means decision, reason and write count matched the fixture,
including expected blocks. Exit 1 means a mismatch. An invalid ID exits 2 with a
diagnostic on stderr. A single case skips the separate concurrent replay test.

## Reproduce the evaluation

    python -m unittest discover -s tests -v
    python -m scopelock benchmark --repeat 5 --out reports/study --open

The benchmark emits index.html and results.json. Exit 0 means the labeled outcomes, write counts and simultaneous replay check matched. Exit 1 signals a regression. Treat exit 2 and any other error as incomplete. A demo pass never authorizes a real operation. The dashboard counts distinct scenarios in the first run and pools timings over all repetitions. The saved evidence folder contains the original sample. Use a separate directory for new experiments.

The 61 synthetic scenarios are in scopelock/cases.json. Regenerate with python make_dataset.py. Each row contains the target and alternate value, action argument, mutation, expected decision and reason. The first two reference rules are simplified predicates. They are not vendors' products. Read docs/ScopeLock-Study.pdf for methods, results and limitations.

## Trusted host example

```python
from scopelock import Action, Gate

gate = Gate("private-lab.db")
payment = Action("north", "payment", "vendor-17", 50000)
gate.target(payment, "bank-A")
gate.permission(payment, "planner", True)
view = gate.preview(payment, ["planner"])
print(view)
if input("Confirm with APPROVE: ") == "APPROVE":
    ticket = gate.approve(view, "reviewer", ttl=120)
    gate.target(payment, "bank-B")
    print(gate.execute(ticket, payment, ["planner"]))
```

Only a trusted host may set permissions, resolve targets, authenticate identities and approve. Never accept a reviewer or agent chain provided by a model. This example uses synthetic identities. Read docs/ARCHITECTURE.md before adapting.

## Optional MCP demonstration

Install the optional SDK in an isolated environment with python -m pip install "mcp==1.29.0". From the extracted root run python -m integration.mcp_check for an automated local stdio test. The test uses a temporary database.

For manual testing, work in a private local directory. New POSIX databases request mode 0600. Check existing files and Windows access permissions yourself. The history command reads an existing event log without initializing a database.

    python -m scopelock issue payment --db demo.db
    python -m scopelock change payment --db demo.db
    python -m scopelock issue payment --db demo.db
    python -m scopelock history --db demo.db

The reviewer enters APPROVE to issue a short-lived ticket. The change command moves the synthetic destination. Each issue prints a new ticket after approval. Use python -m scopelock revoke TICKET --db demo.db to cancel an open ticket. Multiple separately issued tickets are separate authorizations.

Configure a trusted local MCP client to launch python -m scopelock serve --db ABSOLUTE_DB_PATH over stdio. The single tool commit_simulation takes ticket, tenant, operation, resource and argument. Use the displayed action values and the first ticket to observe REVIEW after a change. A new ticket can commit once. The session always represents planner. Do not share this file or run the server as a network service.

## Maintenance

The package uses the MIT license. The CI workflow is configured for Linux and Windows. See VALIDATION.md for executed tests. The project includes a local demonstration of authorization logic. Authentication, remote atomicity and real business integrations remain deployment work.

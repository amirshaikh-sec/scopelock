# Architecture and security boundaries

## Trusted boundary

The operator controls the Python host, SQLite file, host clock, identities, resource aliases, permissions and review UI. An MCP agent receives a short-lived approval handle and can request the single simulated effect. The agent must have no file, shell or administrative access to the host. A user who can edit the database can change policy or forge history. This lab provides neither operating-system isolation nor identity authentication.

## Request path

1. The host supplies an immutable Action with tenant, operation, resource and typed argument. Payments use whole INR, email uses an immutable message alias, HR uses an access role and cloud uses a pause or resume command.
2. The trusted resolver maps each resource to a bank account, sorted recipient list, employee ID or project ID. A revision increases whenever the meaningful mapping changes. An email reorder is ignored. A changed and restored mapping retains its higher revision.
3. Preview checks scope and returns a canonical JSON string for review. The host displays that exact string. Approval regenerates it and rejects a stale preview. A reviewer outside the agent chain confirms a ticket with a lifetime of 1 to 3,600 seconds.
4. Execution obtains a SQLite writer reservation with BEGIN IMMEDIATE. It verifies the handle, status, agent path, requested fields, current permissions, expiry and destination revision. Every agent needs its own resource permission. Each additional hop also needs an explicit parent edge. Up to four distinct agents are allowed.
5. An allowed request inserts exactly one simulated effect, consumes the ticket and records an audit event in a single transaction. The ticket is the primary key of the effect. A write failure rolls back the transaction. Repeated calls are blocked. A retry after an ambiguous client timeout should inspect the ledger.
6. A changed destination or first observed expiry requires review. Revoked permissions invalidate the ticket when observed. A mismatched request does not consume the legitimate user's ticket. Revocation by the original reviewer closes the ticket immediately.

## Limitations and deployment requirements

- SQLite serializes writers to this database only. Calls to banks, mail servers and clouds cannot be rolled back by SQLite. A real service needs backend-enforced version conditions, scoped identities, idempotency, delivery tracking and reconciliation. Never append an external send after a local ALLOW and assume equivalent guarantees.
- The ledger deduplicates each ticket, not independently approved copies of the same business request. A production payment needs a unique business operation ID.
- Scope grants are per tenant, operation and resource. The approved argument is exact. There is no budget policy, global suspension or delegated lifetime beyond the ticket. Revocation followed by regrant between observations is invisible unless the approval itself was cancelled.
- All target changes must pass through the trusted resolver. Content behind message IDs must be immutable. Real directory nesting, arbitrary alias graphs, hidden tool defaults and changing model interpretations are outside coverage.
- Use a private local directory. Gate requests owner-only access (0600) when creating a new database on POSIX. Existing permissions remain unchanged. Check them before reuse. On Windows, restrict access with directory ACLs. A running Gate opens its ledger in read/write mode without creating a replacement if it disappears.
- The history command opens an existing database read-only. It reports an incomplete run (exit 2) if the events table is absent. It reads committed events and does not check the completeness or authenticity of the records.
- Protect the database, its journal, console and backups. History contains sensitive handles and identifiers. Console history masks ticket values in the history view only. Do not put secrets or real customer records into this lab.
- The benchmark uses a simulated clock for expiration. Public deployments require a reliable time source and bounded retries. No public HTTP endpoint or LLM is involved.

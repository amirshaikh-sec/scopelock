"""Trusted host API. The sole effect backend is a local simulation ledger."""
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

FIELDS = {"payment": "account", "email": "members", "hr": "employee", "cloud": "project"}
SCHEMA = """
CREATE TABLE IF NOT EXISTS targets(
 tenant TEXT, operation TEXT, resource TEXT, value TEXT, revision INTEGER,
 PRIMARY KEY(tenant,operation,resource));
CREATE TABLE IF NOT EXISTS permissions(
 tenant TEXT, operation TEXT, resource TEXT, principal TEXT, parent TEXT,
 PRIMARY KEY(tenant,operation,resource,principal,parent));
CREATE TABLE IF NOT EXISTS tickets(
 id TEXT PRIMARY KEY, proposal TEXT, reviewer TEXT, expiry REAL, status TEXT);
CREATE TABLE IF NOT EXISTS effects(
 id TEXT PRIMARY KEY, action TEXT, destination TEXT, executor TEXT);
CREATE TABLE IF NOT EXISTS events(
 seq INTEGER PRIMARY KEY, at REAL, id TEXT, decision TEXT, reason TEXT, actor TEXT);
"""


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def validate(ok):
    if not ok:
        raise ValueError("Invalid action, identity, target or lifetime")


def ident(value):
    validate(type(value) is str and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}", value))
    return value


@dataclass(frozen=True)
class Action:
    tenant: str
    operation: str
    resource: str
    argument: object

    def __post_init__(self):
        for x in (self.tenant, self.operation, self.resource):
            ident(x)
        validate(self.operation in FIELDS)
        if self.operation == "payment":
            validate(type(self.argument) is int and 0 < self.argument <= 10**10)
        elif self.operation == "hr":
            validate(self.argument in ("reader", "editor"))
        elif self.operation == "cloud":
            validate(self.argument in ("pause", "resume"))
        else:
            ident(self.argument)

    def key(self):
        return (self.tenant, self.operation, self.resource)

    def data(self):
        return dict(tenant=self.tenant, operation=self.operation,
                    resource=self.resource, argument=self.argument)


def chain(path):
    validate(type(path) in (tuple, list) and 1 <= len(path) <= 4)
    names = [ident(name) for name in path]
    validate(len(set(names)) == len(names))
    return names


def _database_uri(path, mode):
    # Treat the supplied path as a literal filename, including spaces and URI punctuation.
    return Path(os.fsdecode(path)).absolute().as_uri() + "?mode=" + mode


def read_history(path):
    """Inspect an existing lab database without initializing it or taking a writer lock."""
    with closing(sqlite3.connect(_database_uri(path, "ro"), uri=True, timeout=15)) as db:
        return db.execute("SELECT seq,at,id,decision,reason,actor FROM events ORDER BY seq").fetchall()


class Gate:
    """Open one connection per transaction. Use a private, file-backed database."""

    def __init__(self, path, clock=time.time):
        path = os.fsdecode(path)
        validate(path not in ("", ":memory:"))
        self.path, self.clock = Path(path).absolute(), clock
        # Set POSIX permissions at creation. Leave existing files and the process umask alone.
        try:
            self.path.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            pass
        # Do not recreate a missing ledger on a later connection.
        self._uri = _database_uri(self.path, "rw")
        with self.transaction() as db:
            for statement in SCHEMA.split(";"):
                if statement.strip():
                    db.execute(statement)

    @contextmanager
    def transaction(self):
        db = sqlite3.connect(self._uri, uri=True, timeout=15, isolation_level=None)
        try:
            db.execute("BEGIN IMMEDIATE")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def target(self, action, value):
        if action.operation == "email":
            validate(type(value) is list and 1 <= len(value) <= 500)
            value = sorted(ident(x) for x in value)
            validate(len(set(value)) == len(value))
        else:
            ident(value)
        with self.transaction() as db:
            db.execute("""INSERT INTO targets VALUES(?,?,?,?,1)
              ON CONFLICT(tenant,operation,resource) DO UPDATE
              SET value=excluded.value, revision=targets.revision+1
              WHERE targets.value<>excluded.value""", (*action.key(), encode(value)))

    def permission(self, action, principal, allow, parent=None):
        ident(principal)
        validate(type(allow) is bool)
        if parent is not None:
            ident(parent)
            validate(parent != principal)
        with self.transaction() as db:
            params = (*action.key(), principal, parent or "")
            if allow:
                db.execute("INSERT OR IGNORE INTO permissions VALUES(?,?,?,?,?)", params)
            else:
                db.execute("""DELETE FROM permissions WHERE tenant=? AND operation=?
                           AND resource=? AND principal=? AND parent=?""", params)

    @staticmethod
    def _current(db, action, names):
        for i, name in enumerate(names):
            parents = [""] if i == 0 else ["", names[i-1]]
            for parent in parents:
                if not db.execute("""SELECT 1 FROM permissions WHERE tenant=? AND operation=?
                     AND resource=? AND principal=? AND parent=?""", (*action.key(), name, parent)).fetchone():
                    return None, "delegation_revoked" if parent else "permission_revoked"
        row = db.execute("""SELECT value,revision FROM targets
                         WHERE tenant=? AND operation=? AND resource=?""", action.key()).fetchone()
        if not row:
            return None, "target_unavailable"
        return dict(action=action.data(), agents=names, destination=json.loads(row[0]),
                    revision=row[1]), None

    def preview(self, action, agents):
        with self.transaction() as db:
            view, error = self._current(db, action, chain(agents))
            if error:
                raise PermissionError(error)
            return encode(view)

    def _record(self, db, ticket, outcome, reason, actor):
        db.execute("INSERT INTO events(at,id,decision,reason,actor) VALUES(?,?,?,?,?)",
                   (self.clock(), ticket, outcome, reason, actor))
        return {"decision": outcome, "reason": reason}

    def approve(self, preview, reviewer, ttl=120):
        """Trusted reviewer confirms the exact immutable string presented by the host."""
        ident(reviewer)
        validate(type(ttl) is int and 1 <= ttl <= 3600)
        proposal = json.loads(preview)
        action = Action(**proposal["action"])
        names = chain(proposal["agents"])
        validate(reviewer not in names)
        with self.transaction() as db:
            current, error = self._current(db, action, names)
            if error or encode(current) != preview:
                raise PermissionError(error or "preview_changed")
            ticket = secrets.token_hex(16)
            db.execute("INSERT INTO tickets VALUES(?,?,?,?,?)",
                       (ticket, preview, reviewer, self.clock() + ttl, "open"))
            self._record(db, ticket, "APPROVED", "confirmed", reviewer)
            return ticket

    def revoke(self, ticket, reviewer):
        ident(ticket)
        ident(reviewer)
        with self.transaction() as db:
            changed = db.execute("""UPDATE tickets SET status='revoked'
                     WHERE id=? AND reviewer=? AND status='open'""", (ticket, reviewer)).rowcount
            if not changed:
                raise PermissionError("not_open_or_wrong_reviewer")
            self._record(db, ticket, "REVOKED", "reviewer_cancelled", reviewer)

    def execute(self, ticket, action, agents):
        """Host supplies the authenticated chain separately from the agent arguments."""
        ident(ticket)
        names = chain(agents)
        with self.transaction() as db:
            def finish(decision, reason, status=None):
                if status:
                    db.execute("UPDATE tickets SET status=? WHERE id=?", (status, ticket))
                return self._record(db, ticket, decision, reason, names[-1])

            row = db.execute("SELECT proposal,expiry,status FROM tickets WHERE id=?", (ticket,)).fetchone()
            if not row:
                return finish("BLOCK", "unknown_approval")
            raw, expiry, status = row
            if status != "open":
                return finish("BLOCK", "replay" if status == "spent" else status)
            saved = json.loads(raw)
            if names != saved["agents"]:
                return finish("BLOCK", "wrong_agent")
            if action.data() != saved["action"]:
                return finish("BLOCK", "action_changed")
            current, error = self._current(db, action, names)
            if error:
                return finish("BLOCK", error, "invalidated")
            if self.clock() >= expiry:
                return finish("REVIEW", "expired", "expired")
            if encode(current) != raw:
                return finish("REVIEW", FIELDS[action.operation] + "_changed", "stale")
            db.execute("INSERT INTO effects VALUES(?,?,?,?)",
                       (ticket, encode(current["action"]), encode(current["destination"]), names[-1]))
            return finish("ALLOW", "committed", "spent")

    def history(self):
        return read_history(self.path)

    def count(self):
        with self.transaction() as db:
            return db.execute("SELECT count(*) FROM effects").fetchone()[0]

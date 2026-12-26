import os
import sqlite3
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from scopelock import Gate


class LabStorage(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "lab #1.db"

    def invoke(self, *args, stdin="", **kwargs):
        return subprocess.run(
            [sys.executable, "-m", "scopelock", *args, "--db", str(self.path)],
            input=stdin, capture_output=True, text=True, timeout=30, **kwargs
        )

    @unittest.skipUnless(os.name == "posix", "POSIX mode bits")
    def test_new_database_is_private_and_reopen_preserves_mode(self):
        result = self.invoke("issue", "payment", stdin="\n", umask=0)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.path.chmod(0o640)
        Gate(self.path)
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o640)

    def test_running_gate_does_not_recreate_missing_ledger(self):
        gate = Gate(self.path)
        self.path.rename(self.path.with_suffix(".saved"))
        with self.assertRaises(sqlite3.OperationalError):
            gate.count()
        self.assertFalse(self.path.exists())

    def test_history_does_not_initialize_an_empty_database(self):
        self.path.touch()
        result = self.invoke("history")
        self.assertEqual((result.returncode, result.stdout), (2, ""))
        self.assertIn("INCOMPLETE", result.stderr)
        self.assertEqual(self.path.read_bytes(), b"")

    def test_history_reads_committed_events_and_masks_handles(self):
        issued = self.invoke("issue", "payment", stdin="APPROVE\n")
        self.assertEqual(issued.returncode, 0, issued.stderr)
        ticket = issued.stdout.split("Ticket: ")[1].strip()
        gate = Gate(self.path)
        gate.revoke(ticket, "reviewer")
        before = self.path.read_bytes()
        # A reserved writer lock still permits readers of committed state.
        with gate.transaction():
            result = self.invoke("history")
        self.assertEqual((result.returncode, result.stderr), (0, ""))
        self.assertEqual(self.path.read_bytes(), before)
        self.assertNotIn(ticket, result.stdout)
        self.assertEqual([line.split()[2:] for line in result.stdout.splitlines()], [
            [ticket[:6] + "...", "APPROVED", "confirmed", "reviewer"],
            [ticket[:6] + "...", "REVOKED", "reviewer_cancelled", "reviewer"],
        ])

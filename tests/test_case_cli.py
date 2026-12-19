import io
import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from scopelock.__main__ import cli
from scopelock.bench import dataset


class CaseCommand(unittest.TestCase):
    def invoke(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with patch("sys.argv", ["scopelock", "case", *args]), redirect_stdout(out), redirect_stderr(err):
            try:
                status = cli()
            except SystemExit as exc:
                status = exc.code
        return status, out.getvalue(), err.getvalue()

    def test_list_matches_dataset_without_running_it(self):
        with patch("scopelock.__main__.trial") as trial:
            status, out, err = self.invoke("--list")
            trial.assert_not_called()
        self.assertEqual((status, err), (0, ""))
        ids = json.loads(out)
        self.assertEqual(ids, [case["id"] for case in dataset()])
        self.assertEqual(len(ids), len(set(ids)))

    def test_decision_and_incremental_writes(self):
        for name, decision, writes in [
            ("payment-unchanged", "ALLOW", 1),
            ("payment-changed_back", "REVIEW", 0),
            ("payment-second_use", "BLOCK", 0),
        ]:
            with self.subTest(name=name):
                status, out, err = self.invoke(name)
                self.assertEqual((status, err), (0, ""))
                row = json.loads(out)
                self.assertEqual((row["id"], row["decision"], row["writes"]), (name, decision, writes))
                self.assertEqual(row["reason"], row["expected_reason"])
                self.assertEqual(row["expected_writes"], writes)
                self.assertTrue(row["matched"])

    def test_wrong_expected_reason_is_a_regression(self):
        case = dict(dataset()[0], reason="incorrect")
        with patch("scopelock.__main__.dataset", return_value=[case]):
            status, out, err = self.invoke(case["id"])
        self.assertEqual((status, err), (1, ""))
        self.assertFalse(json.loads(out)["matched"])

    def test_invalid_selection_never_runs_a_trial(self):
        with patch("scopelock.__main__.trial") as trial:
            for args in [(), ("unknown",), ("--list", "payment-unchanged")]:
                status, out, err = self.invoke(*args)
                self.assertEqual((status, out), (2, ""))
                self.assertTrue(err)
            trial.assert_not_called()

    def test_duplicate_id_is_incomplete(self):
        case = dataset()[0]
        with patch("scopelock.__main__.dataset", return_value=[case, case]):
            status, out, err = self.invoke(case["id"])
        self.assertEqual((status, out), (2, ""))
        self.assertIn("Duplicate case ID", err)

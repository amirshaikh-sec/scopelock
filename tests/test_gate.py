from dataclasses import replace
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import json
import sqlite3
import tempfile
import threading
import unittest

from scopelock import Action, Gate
from scopelock.bench import benchmark, dataset, passed, prepare, race, trial, write


class Security(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name)/"test.db"
        self.now = 10
        self.g = Gate(self.path,clock=lambda:self.now)
        self.a, self.names = prepare(self.g,dataset()[0])
        self.preview = self.g.preview(self.a,self.names)
        self.token = self.g.approve(self.preview,"owner",ttl=5)

    def consume(self):
        return self.g.execute(self.token,self.a,self.names)["reason"]

    def test_malformed_payment(self):
        for value in (False, 0, -1, "100", 1.5,10**11):
            with self.assertRaises(ValueError):
                replace(self.a,argument=value)

    def test_approver_separation(self):
        self.assertRaises(ValueError,self.g.approve,self.preview,"planner")

    def test_invalid_duration(self):
        for value in (0, False, 3601):
            self.assertRaises(ValueError,self.g.approve,self.preview,"owner",value)

    def test_invalid_chain(self):
        for names in ([],["a","a"],["a","b","c","d","e"],"worker"):
            self.assertRaises(ValueError,self.g.preview,self.a,names)

    def test_delegation_requires_own_scope(self):
        self.g.permission(self.a,"worker",True,"planner")
        self.assertRaises(PermissionError,self.g.preview,self.a,["planner","worker"])

    def test_stale_preview(self):
        self.g.target(self.a,"new-bank")
        self.assertRaises(PermissionError,self.g.approve,self.preview,"owner")

    def test_tampered_preview(self):
        self.assertRaises(PermissionError,self.g.approve,self.preview.replace("bank-A","bank-X"),"owner")

    def test_new_approval_required(self):
        self.g.target(self.a,"new-bank")
        self.assertEqual(self.consume(),"account_changed")
        self.g.target(self.a,"bank-A")
        self.assertEqual(self.consume(),"stale")
        self.token=self.g.approve(self.g.preview(self.a,self.names),"owner")
        self.assertEqual(self.consume(),"committed")

    def test_revoke_owner(self):
        self.assertRaises(PermissionError,self.g.revoke,self.token,"other")
        self.assertEqual(self.consume(),"committed")

    def test_expiry_closed(self):
        self.now = 15
        self.assertEqual(self.consume(),"expired")
        self.now = 10
        self.assertEqual(self.consume(),"expired")

    def test_permission_regrant(self):
        self.g.permission(self.a,"planner",False)
        self.assertEqual(self.consume(),"permission_revoked")
        self.g.permission(self.a,"planner",True)
        self.assertEqual(self.consume(),"invalidated")

    def test_cross_operation(self):
        b = Action("north","email","vendor-17","doc")
        self.assertEqual(self.g.execute(self.token,b,self.names)["decision"],"BLOCK")
        self.assertEqual(self.g.count(),0)

    def test_id_validation(self):
        self.assertRaises(ValueError,replace,self.a,tenant="<script>")

    def test_duplicate_recipients(self):
        self.assertRaises(ValueError,self.g.target,Action("a","email","b","body"),["x","x"])

    def test_rollback_on_audit_failure(self):
        with self.g.transaction() as db:
            db.execute("""CREATE TRIGGER fail BEFORE INSERT ON events
            BEGIN SELECT RAISE(ABORT,'stop'); END""")
        self.assertRaises(sqlite3.IntegrityError,self.consume)
        self.assertEqual(self.g.count(),0)
        with self.g.transaction() as db:
            db.execute("DROP TRIGGER fail")
        self.assertEqual(self.consume(),"committed")

    def test_durable_ticket(self):
        self.assertEqual(self.consume(),"committed")
        self.g = Gate(self.path)
        self.assertEqual(self.consume(),"replay")

    def test_competing_target_writer(self):
        started = threading.Event()
        def competing():
            started.set()
            return self.consume()
        with ThreadPoolExecutor(max_workers=1) as pool:
            with self.g.transaction() as db:
                db.execute("UPDATE targets SET revision=revision+1, value=?", (json.dumps("bank-C"),))
                attempt=pool.submit(competing)
                self.assertTrue(started.wait(5))
            self.assertEqual(attempt.result(),"account_changed")
        self.assertEqual(self.g.count(),0)

    def test_parallel_approval(self):
        result=race(self.path)
        self.assertEqual((result["commits"],result["replays"],result["writes"]),(1,7,1))

    def test_trace(self):
        self.consume()
        self.consume()
        self.assertEqual([r[3] for r in self.g.history()],["APPROVED","ALLOW","BLOCK"])

    def test_report(self):
        result=benchmark()
        self.assertTrue(passed(result))
        self.assertEqual((result["cases"],result["legitimate"],result["unsafe"]),(61,13,48))
        self.assertEqual(len({r["id"] for r in result["results"]}),61)
        write(result,self.path.parent)
        self.assertNotIn("__REPORT__",(self.path.parent/"index.html").read_text(encoding="utf8"))

    def test_unknown_target(self):
        a=replace(self.a,resource="missing")
        self.g.permission(a,"planner",True)
        self.assertRaises(PermissionError,self.g.preview,a,self.names)


class Scenarios(unittest.TestCase):
    pass


def scenario(case):
    def run(self):
        with tempfile.TemporaryDirectory() as d:
            result=trial(Path(d)/"case.db",case)
            self.assertTrue(result["matched"],result)
    return run


for case in dataset():
    setattr(Scenarios,"test_"+case["id"].replace("-","_"),scenario(case))

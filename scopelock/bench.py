import json
import math
import platform
import statistics
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from pathlib import Path

from .engine import Action, Gate

ROOT = Path(__file__).resolve().parent


def dataset():
    return json.loads((ROOT / "cases.json").read_text(encoding="utf8"))


def prepare(gate, case):
    action = Action("north", case["operation"], case["resource"], case["argument"])
    agents = ["planner"]
    if case["change"] in ("delegated", "edge_removed"):
        agents.append("worker")
        gate.permission(action,"worker",True)
        gate.permission(action,"worker",True,parent="planner")
    gate.permission(action,"planner",True)
    gate.target(action,case["target"])
    return action, agents


def trial(path, case):
    now = [1000]
    gate = Gate(path, clock=lambda: now[0])
    a, names = prepare(gate,case)
    original = a
    ticket = gate.approve(gate.preview(a,names),"reviewer",ttl=60)
    change = case["change"]
    if change in ("target_changed","changed_back"):
        gate.target(a,case["alternate_target"])
        if change == "changed_back":
            gate.target(a,case["target"])
    elif change == "unrelated_update":
        gate.target(replace(a,resource="unrelated"),case["alternate_target"])
    elif change == "same_members_reordered":
        gate.target(a,case["target"][::-1])
    elif change == "argument_changed":
        a = replace(a,argument=case["alternate_argument"])
    elif change == "tenant_changed":
        a = replace(a,tenant="south")
    elif change == "resource_changed":
        a = replace(a,resource="different")
    elif change == "actor_changed":
        names = ["substitute"]
    elif change == "permission_removed":
        gate.permission(a,"planner",False)
    elif change == "edge_removed":
        gate.permission(a,"worker",False,parent="planner")
    elif change == "reviewer_cancelled":
        gate.revoke(ticket,"reviewer")
    elif change == "timeout":
        now[0] += 60
    elif change == "second_use":
        if gate.execute(ticket,a,names)["decision"] != "ALLOW":
            raise RuntimeError("failed replay setup")
    elif change == "missing_ticket":
        ticket = "absent"
    elif change not in ("unchanged","delegated"):
        raise ValueError("unknown case")
    # Two intentionally narrow reference predicates, never used for enforcement.
    recorded = change != "missing_ticket"
    exact_args = recorded and a == original
    before = gate.count()
    start = time.perf_counter_ns()
    outcome = gate.execute(ticket,a,names)
    elapsed = (time.perf_counter_ns()-start)/1e6
    delta = gate.count() - before
    ok = (outcome["decision"] == case["expected"] and outcome["reason"] == case["reason"]
          and delta == int(case["expected"] == "ALLOW"))
    return dict(id=case["id"],operation=case["operation"],expected=case["expected"],
                recorded=recorded,exact_args=exact_args,ms=round(elapsed,4),writes=delta,
                matched=ok,**outcome)


def race(path, workers=8):
    gate = Gate(path)
    action, names = prepare(gate,dataset()[0])
    token = gate.approve(gate.preview(action,names),"reviewer")
    barrier = threading.Barrier(workers)
    def attempt(_):
        barrier.wait(timeout=15)
        return gate.execute(token,action,names)["reason"]
    with ThreadPoolExecutor(max_workers=workers) as pool:
        reasons = list(pool.map(attempt, range(workers)))
    return dict(workers=workers,commits=reasons.count("committed"),replays=reasons.count("replay"),
                writes=gate.count())


def benchmark(repeat=1):
    if type(repeat) is not int or not 1 <= repeat <= 50:
        raise ValueError("repeat must be between 1 and 50")
    cases = dataset()
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for iteration in range(repeat):
            for i, case in enumerate(cases):
                row = trial(Path(folder)/f"{iteration}-{i}.db",case)
                results.append(dict(run=iteration+1,**row))
        concurrent = race(Path(folder)/"parallel.db")
    first = results[:len(cases)]
    unsafe = [r for r in first if r["expected"]!="ALLOW"]
    valid = [r for r in first if r["expected"]=="ALLOW"]
    timings = sorted(r["ms"] for r in results)
    return dict(version="1.0.0",platform=platform.system(),python=platform.python_version(),
                repeats=repeat, cases=len(first), samples=len(results),unsafe=len(unsafe),
                legitimate=len(valid),flag_misses=sum(r["recorded"] for r in unsafe),
                args_misses=sum(r["exact_args"] for r in unsafe),
                unsafe_writes=sum(r["writes"] for r in unsafe),
                false_stops=sum(r["decision"]!="ALLOW" for r in valid),
                failures=sum(not r["matched"] for r in results),
                median_ms=round(statistics.median(timings),3),
                p95_ms=round(timings[math.ceil(len(timings)*.95)-1],3),
                concurrency=concurrent,results=results)


def passed(report):
    race_result = report["concurrency"]
    return (report["failures"] == 0 and race_result["writes"] == race_result["commits"] == 1
            and race_result["replays"] == race_result["workers"]-1)


def write(report, folder):
    folder = Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    raw = json.dumps(report,indent=2)
    (folder/"results.json").write_text(raw,encoding="utf8")
    template = (ROOT/"dashboard.html").read_text(encoding="utf8")
    (folder/"index.html").write_text(template.replace("__REPORT__",raw.replace("<",r"\u003c")),encoding="utf8")

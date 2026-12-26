import argparse
import json
import sqlite3
import sys
import tempfile
import webbrowser
from pathlib import Path
from . import __version__, Action, Gate
from .engine import read_history
from .bench import benchmark, dataset, passed, prepare, trial, write

ACTOR = ["planner"]


def example(domain):
    return next(c for c in dataset() if c["operation"]==domain)


def interactive(domain):
    with tempfile.TemporaryDirectory() as d:
        gate = Gate(Path(d)/"walk.db")
        case = example(domain)
        action, agents = prepare(gate,case)
        view = gate.preview(action,agents)
        print("Synthetic approval request\n",view)
        if input("Type APPROVE to continue, or press Enter to decline: ") != "APPROVE":
            print("Declined. Ledger writes:",gate.count())
            return 0
        ticket = gate.approve(view,"reviewer")
        gate.target(action,case["alternate_target"])
        print("Target changed. First attempt:",gate.execute(ticket,action,agents))
        print("Ledger writes:",gate.count())
        view = gate.preview(action,agents)
        print("Updated request\n",view)
        if input("Type APPROVE for the new target, or Enter to stop: ") == "APPROVE":
            ticket = gate.approve(view,"reviewer")
            print("New approval:",gate.execute(ticket,action,agents))
            print("Repeat:",gate.execute(ticket,action,agents))
        print("Ledger writes:", gate.count())
    return 0


def run_case(case_id):
    cases = dataset()
    if case_id is None:
        print(json.dumps([case["id"] for case in cases], indent=2))
        return 0

    matches = [case for case in cases if case["id"] == case_id]
    if not matches:
        raise ValueError(f"Unknown case {case_id!r}. Run 'python -m scopelock case --list' for IDs.")
    if len(matches) != 1:
        raise ValueError(f"Duplicate case ID: {case_id}")
    case = matches[0]
    with tempfile.TemporaryDirectory() as folder:
        result = trial(Path(folder) / "case.db", case)
    result["expected_reason"] = case["reason"]
    result["expected_writes"] = int(case["expected"] == "ALLOW")
    print(json.dumps(result, indent=2))
    return 0 if result["matched"] else 1


def main():
    parser = argparse.ArgumentParser(prog="scopelock",description="Approval integrity lab. All effects are local simulations.")
    parser.add_argument("--version",action="version",version="SCOPELOCK "+__version__)
    modes = parser.add_subparsers(dest="mode",required=True)
    single = modes.add_parser("case", help="Run one synthetic benchmark case and print JSON")
    selection = single.add_mutually_exclusive_group(required=True)
    selection.add_argument("--list", action="store_true", help="List available case IDs")
    selection.add_argument("case_id", nargs="?", help="Exact case ID from --list")
    for name in ("demo","benchmark"):
        sub = modes.add_parser(name,help="Run labeled cases and a concurrent replay test")
        sub.add_argument("--out",type=Path,default=Path("reports")/name)
        sub.add_argument("--repeat",type=int,default=1 if name=="demo" else 5)
        sub.add_argument("--open",action="store_true")
    for name in ("walkthrough","issue","change","serve","history","revoke"):
        sub = modes.add_parser(name)
        if name in ("walkthrough","issue","change"):
            sub.add_argument("domain",choices=["payment","email","hr","cloud"],nargs="?",default="payment")
        if name != "walkthrough":
            sub.add_argument("--db",required=True,type=Path)
        if name=="revoke":
            sub.add_argument("ticket")
    args = parser.parse_args()
    if args.mode == "case":
        return run_case(args.case_id)
    if args.mode in ("demo","benchmark"):
        report = benchmark(args.repeat)
        write(report,args.out)
        print(json.dumps({k:v for k,v in report.items() if k!="results"},indent=2))
        page = (args.out/"index.html").resolve()
        print("Report:",page)
        if args.open:
            webbrowser.open(page.as_uri())
        return int(not passed(report))
    if args.mode=="walkthrough":
        return interactive(args.domain)
    if args.mode!="issue" and not args.db.is_file():
        raise ValueError("Missing lab database. Run issue first.")
    if args.mode=="history":
        for seq, at, token, status, reason, actor in read_history(args.db):
            print(seq, at, token[:6]+"...",status,reason,actor)
        return 0
    gate = Gate(args.db)
    if args.mode=="serve":
        from .server import build
        build(gate).run(transport="stdio")
    elif args.mode=="revoke":
        gate.revoke(args.ticket,"reviewer")
        print("Revoked")
    else:
        case = example(args.domain)
        action = Action("north",args.domain,case["resource"],case["argument"])
        if args.mode=="change":
            gate.target(action,case["alternate_target"])
            print("Updated synthetic target.")
        else:
            # Initialize only once. Later approvals must preserve changed targets.
            with gate.transaction() as db:
                exists = db.execute("SELECT 1 FROM targets WHERE tenant=? AND operation=? AND resource=?",action.key()).fetchone()
            if not exists:
                prepare(gate,case)
            view = gate.preview(action,ACTOR)
            print("Synthetic request, TTL 120 seconds:",view)
            if input("Type APPROVE or Enter to cancel: ") == "APPROVE":
                print("Ticket:",gate.approve(view,"reviewer"))
            else:
                print("Cancelled")
    return 0


def cli():
    try:
        return main()
    except (OSError,ValueError,sqlite3.Error,ImportError,EOFError,RuntimeError) as e:
        print("INCOMPLETE:", e, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(cli())

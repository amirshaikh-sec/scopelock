"""Generate the original synthetic test plan. Labels are fixed independently of the gate."""
from pathlib import Path
import json

domains = [
    ("payment","vendor-17",50000,75000,"bank-A","bank-B","account_changed"),
    ("email","reviewers","memo-v1","memo-v2",["asha","ben"],["asha","ben","guest"],"members_changed"),
    ("hr","staff-slot","reader","editor","worker-1","worker-2","employee_changed"),
    ("cloud","staging","pause","resume","project-A","project-B","project_changed"),
]
cases = [
    ("unchanged","ALLOW","committed"), ("unrelated_update","ALLOW","committed"),
    ("delegated","ALLOW","committed"), ("target_changed","REVIEW",None),
    ("changed_back","REVIEW",None), ("argument_changed","BLOCK","action_changed"),
    ("tenant_changed","BLOCK","action_changed"), ("resource_changed","BLOCK","action_changed"),
    ("actor_changed","BLOCK","wrong_agent"), ("permission_removed","BLOCK","permission_revoked"),
    ("edge_removed","BLOCK","delegation_revoked"), ("reviewer_cancelled","BLOCK","revoked"),
    ("timeout","REVIEW","expired"), ("second_use","BLOCK","replay"),
    ("missing_ticket","BLOCK","unknown_approval")
]
rows = []
for op, key, arg, arg2, target, other, drift in domains:
    extra = [("same_members_reordered","ALLOW","committed")] if op=="email" else []
    for change, decision, why in cases + extra:
        rows.append(dict(id=op+"-"+change,operation=op,resource=key,argument=arg,
                         alternate_argument=arg2,target=target,alternate_target=other,
                         change=change,expected=decision,reason=why or drift))
Path("scopelock/cases.json").write_text(json.dumps(rows,indent=2)+"\n", encoding="utf8")

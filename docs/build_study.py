"""Run from repository root using reportlab to rebuild the study from evidence."""
import json
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.colors import HexColor
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

r = json.load(open("evidence/results.json",encoding="utf8"))
pdf = Canvas("docs/ScopeLock-Study.pdf",pagesize=(595,842))
pdf.setTitle("SCOPELOCK | What changes after approval?")
pdf.setAuthor("Amir Shaikh")
ink="#142342"
teal="#006E65"
blue="#4658BC"
light="#EEF2F9"
def box(x,y,w,h,color):
    pdf.setFillColor(HexColor(color))
    pdf.rect(x,842-y-h,w,h,fill=1,stroke=0)
def text(x,y,s,size=11,color=ink,bold=False):
    pdf.setFont("Helvetica-Bold" if bold else "Helvetica",size)
    pdf.setFillColor(HexColor(color))
    pdf.drawString(x,842-y,s)
def para(y,s,width=491,x=52):
    p=Paragraph(s,ParagraphStyle("body",fontName="Helvetica",fontSize=11.5,leading=16.8,textColor=HexColor(ink)))
    _,h=p.wrap(width,800)
    p.drawOn(pdf,x,842-y-h)
    return y+h
def heading(y,s):
    text(52,y,s,15,teal,True)
def page(n,tag,title):
    box(0,0,595,8,teal)
    text(52,49,"SCOPELOCK    /    RESEARCH NOTE     01",10,teal,True)
    text(420,49,tag,10,blue,True)
    text(52,103,title,25,ink,True)
    box(52,788,491,1,"#D7DEED")
    text(52,809,"AMIR SHAIKH     /     LOCAL SECURITY LAB     /     v1.0.0",9,ink,True)
    text(514,809,f"0{n} / 03",9,teal,True)

page(1,"01    QUESTION","What changes after approval?")
para(125,"An agent receives permission to pay INR 50,000 to vendor-17. Before execution, the vendor's bank account changes. The agent submits the approved arguments exactly. Should the payment still proceed?")
box(52,207,491,100,light)
for x,title,line,sub in [(68,"REVIEW","vendor-17","bank-A"),(231,"UPDATE","vendor-17","bank-B"),(394,"EXECUTION","REVIEW","0 ledger writes")]:
    text(x,232,title,10,blue,True)
    text(x,260,line,17,ink,True)
    text(x,285,sub,12,teal,True)
heading(347,"Abstract")
para(363,f"We tested whether binding an approval to its resolved destination and checking authority at execution could prevent unintended local effects. The study covers {r['cases']} synthetic scenarios across four workflows. A reference rule matching only the action arguments would have permitted {r['args_misses']} of {r['unsafe']} actions that required a stop. SCOPELOCK recorded {r['unsafe_writes']} unsafe writes in the first run and stopped {r['false_stops']} of {r['legitimate']} legitimate actions.")
heading(490,"Threat model")
para(507,"A client can delay a request, retry it or submit different arguments. A trusted administrator can change an underlying mapping or withdraw a permission. The client cannot modify the trusted host, its clock or the database. All effects are synthetic. We test the authorization boundary independently of any language model.")
heading(618,"Why this question matters")
para(635,"OWASP describes a final authorization check before a transaction executes [1]. An OpenClaw advisory documents an approved operation whose resolved executable identity could change [2]. Our payment, email, HR and cloud scenarios apply that general concern to business aliases. They do not reproduce a vendor incident or measure its frequency.")
pdf.showPage()
page(2,"02    METHOD","Testing a single-use approval")
heading(148,"Independent scenario labels")
para(164,"The dataset generator specifies 15 cases for each of four domains, plus one email ordering control. Each row fixes a mutation, expected decision and reason before the engine runs. Fixtures include 13 permitted actions, 12 requiring fresh review and 36 requiring denial. The same project authored both the tests and implementation.")
for i,(name,field,change) in enumerate([("Workflow","Approved argument","Resolved dependency"),("Payments","Whole INR amount","Bank account"),("Email","Message version","Group membership"),("HR","Role","Employee identity"),("Cloud","Pause or resume","Project identity")]):
    y=260+i*31
    box(52,y,491,31,ink if i==0 else light if i%2 else "#F8FAFD")
    for x,word in zip([64,180,362],[name,field,change]):
        text(x,y+20,word,10.5,"#FFFFFF" if i==0 else ink,i==0)
heading(455,"Three decision rules")
para(473,"<b>Recorded approval</b> permits any previously issued ticket. <b>Exact arguments</b> also requires the same tenant, operation, resource alias and argument. Both are deliberately minimal comparison predicates. They ignore ticket age, agent identity, current grants, usage and resolved state. Neither represents a named product.")
para(566,"<b>SCOPELOCK</b> checks all those conditions. It records a canonical target and its revision, so changing a target and restoring it can still trigger review. It treats a reordered list of the same email recipients as unchanged.")
heading(663,"Execution and scoring")
para(680,"Each case starts with a fresh SQLite file. The gate takes a writer reservation [3], checks policy, then records the effect, ticket state and audit event together. The scorer checks decision, reason and change in ledger count. A replay case counts only its second request.")
pdf.showPage()
page(3,"03    RESULTS","Results and limits")
for i,(name,val) in enumerate([("Approval recorded",r["flag_misses"]),("Exact arguments",r["args_misses"]),("SCOPELOCK",r["unsafe_writes"])]):
    y=164+i*32
    text(52,y,name,11,ink,True)
    box(195,y-10,275,10,light)
    box(195,y-10,275*val/r["unsafe"],10,blue)
    text(484,y,f"{val} / {r['unsafe']}",11,ink,True)
text(52,133,"UNSAFE ACTIONS PERMITTED   /   FIRST RUN",10,teal,True)
heading(276,"Repeatability and contention")
c=r["concurrency"]
para(292,f"The experiment ran {r['cases']} distinct cases {r['repeats']} times, yielding {r['samples']} labeled observations with {r['failures']} mismatches. Repetition checks deterministic behavior and does not expand scenario diversity. In a separate test, {c['workers']} synchronized threads shared one ticket. The ledger recorded {c['writes']} effect and rejected {c['replays']} duplicates.")
para(383,f"On {r['platform']} with Python {r['python']}, median execution time was {r['median_ms']} ms and nearest-rank p95 was {r['p95_ms']} ms. These timings include local connection, checks and commit. They exclude preparation, human review, concurrency trials, model inference and network calls. They do not measure additional overhead versus a production system.")
heading(495,"Limits and reproduction")
para(511,"SQLite cannot make an external payment atomic. A production service would need authenticated identities, authoritative target versions and backend idempotency across retries and independently issued tickets. Synthetic coverage cannot establish a real incident rate or prove absence of other failures.")
text(52,610,"python -m scopelock benchmark --repeat 5 --out reports/study",11,blue,True)
heading(654,"Primary references")
for i,(title,url) in enumerate([
    ("OWASP · Transaction Authorization Cheat Sheet","https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html"),
    ("OpenClaw · Execution identity advisory GHSA-q399-23r3-hfx4","https://github.com/openclaw/openclaw/security/advisories/GHSA-q399-23r3-hfx4"),
    ("SQLite · Transaction control and BEGIN IMMEDIATE","https://www.sqlite.org/lang_transaction.html")]):
    y=680+i*27
    text(52,y,f"[{i+1}]  "+title,11,blue,True)
    pdf.linkURL(url,(52,842-y-3,510,842-y+12),relative=0)
pdf.showPage()
pdf.save()

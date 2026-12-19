# Validation record

Linux release checks, 19 December 2026. Synthetic fixtures only.

| Check | Observation |
| --- | --- |
| Python 3.12.16 and 3.13 | 82 tests per interpreter, including the same 61 dataset cases |
| Five benchmark repetitions | 305 labeled trials, no mismatches |
| One concurrent replay test in the saved report | Eight workers, one committed ledger effect, seven blocked duplicates |
| SQLite fault injection | Audit failure rolled back the simulated effect and left the ticket usable |
| Optional MCP 1.29.0 | Real stdio handshake, tool discovery, altered amount blocked, original committed once, replay rejected |
| Chromium 158 | Local HTML opened at widths 390 and 1440. Workflow filter, outcome filter, search and detail expansion passed |
| Distribution | Offline pip install in a separate virtual environment and execution outside the source tree |

The installed MCP dependencies emitted a Pydantic settings warning about the SDK lifespan annotation. The tested stdio sequence completed successfully. No live identity provider, AI model or external business API was used. The Windows launcher and hosted GitHub Actions workflow are included and have not been executed on Windows or GitHub here.

The numerical results belong to evidence/results.json. To rebuild the PDF install reportlab and run python docs/build_study.py from the source root. The browser test requires Playwright and Chromium. Run python integration/browser_check.py. Set SCOPE_BROWSER to a local Chromium executable if needed.


## Windows observation

The maintainer's PowerShell output on Python 3.14.7 showed 61 cases in one run with zero mismatches, zero unsafe writes and zero false stops. Eight workers produced one write and seven replay rejections. The payment walkthrough recorded REVIEW after an account change, ALLOW after a fresh confirmation and BLOCK on replay. These were Python module commands. No Windows timing or test count from a separate five-run benchmark is assumed.

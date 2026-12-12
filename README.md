# StoreOps Incident Copilot

Store teams report problems in plain words ("espresso machine is leaking and the queue is building"). Today someone reads each message, decides what kind of problem it is, how urgent it is, who should handle it, finds the right instructions and sends them. This project does that first pass in under a millisecond, explains why, and leaves every decision that costs money or touches safety to a person.

**Live demo:** https://storeops-incident-copilot.onrender.com · all data is synthetic, for a fictional café chain. It runs on a free instance that sleeps when idle, so the first visit can take about a minute to wake up.

## What it does

| Step | What happens |
|---|---|
| Clean | Validates the text, masks phone numbers and emails before anything is stored |
| Classify | 7 categories (equipment, IT/POS, supply, staffing, facilities, food safety, safety), a priority from P1 to P4, a confidence score and the reasons |
| Guide | Finds the matching runbook (BM25 search over 10 runbooks) and quotes the safe first steps with a citation |
| Route | Picks the owning team and an SLA deadline for the priority |
| Link | Same store, same problem within 4 hours becomes a duplicate. Three or more stores with the same problem within 45 minutes becomes one probable outage, with a warning drafted for the regional manager |
| Gate | Spending money (vendor callouts) and outage warnings wait for a named person to approve. Safety reports are escalated at once with no self-service steps. Low confidence goes to a person |
| Audit | Every decision, by who and when, is recorded |

Nothing is actually sent. Messages go to an outbox as drafts marked `DRAFT, NOT SENT`. A real deployment would plug Teams, ServiceNow or Jira into one `deliver` function.

## Business impact: what is measured and what is modelled

**Measured here (run `python -m storeops evaluate` and `pytest`):**

- 74 hand-labelled reports: category accuracy 95.9%, macro F1 0.966, routed to the right team 95.9%, priority within one level 97.3% (exact 71.6%)
- Safety recall 100%, with 1 false alarm. CI fails if this drops below 100%
- Median triage time under 1 millisecond
- On the 14-day synthetic dataset about half of incidents needed no person at any point

**Modelled, not measured:** hours and money saved. The dashboard shows the arithmetic and lets you change every assumption. Defaults: 6 minutes to triage by hand, 4 minutes to review a flagged case, 1 minute to glance at an auto-handled one, $25 an hour. With those, the demo data shows about 59% less triage effort. The chain-scale slider (default 1,000 stores at 2 incidents per store per week) shows about 6,000 hours a year. That figure is a what-if. It is only as good as the assumptions, and it needs a real pilot to confirm.

## Run it

```bash
pip install -r requirements-dev.txt
python -m pytest -q                       # 72 tests
python -m storeops evaluate               # writes results/eval_results.md
python -m storeops triage "Freezer reads -4 C, ice cream melting, store 120"
python -m storeops serve                  # dashboard on http://127.0.0.1:7860
docker build -t storeops . && docker run -p 7860:7860 storeops
```

Deployed on Render as a Docker web service (free plan, `PORT=7860`), built directly from this repo.

Optional: set `ANTHROPIC_API_KEY` and Claude is asked for a category only when the rules are unsure (confidence under 0.6). Its answer is validated, it can never lower a safety flag, and without a key everything still works.

## Design choices worth discussing

- **Rules first, model second.** Rules are cheap, instant, explainable and testable. A model is called only on the uncertain tail.
- **Safety is asymmetric.** Wording about gas, fire, injury, sparks or unsafe temperatures always becomes P1 and goes to a person. It is tuned to over-escalate. A false alarm costs minutes, a miss costs far more.
- **Humans approve spending.** Drafting is automatic. Dispatching a vendor needs a named approver.
- **Customer text is untrusted.** It is stored and shown as text, escaped on the page, and never treated as instructions.
- **Runbook steps are only safe checks.** They never tell a store to open panels, touch gas or electrics, or handle pests.

## Limitations (please read)

- The author wrote both the rules and the test set, so the scores show the system behaves as designed, not how it would do on a real company's tickets. A real rollout would start in shadow mode, with people triaging and the copilot only compared against them.
- Remaining misses are listed in `results/eval_results.md`. For example, a burning smell from a blender is treated as a safety event (deliberately cautious).
- English only. Keyword rules will miss unusual wording, which is where the optional Claude step helps.
- No login, and data lives in one SQLite file that resets on restart. This is a demo, not a production service.
- Costs and times are illustrative.

## Layout

```
storeops/   classifier, entities, knowledge (BM25), pipeline, workflow, metrics, storage, llm, seed, evaluate, app, cli
data/       10 runbooks and the labelled evaluation set
templates/, static/   the dashboard (no external dependencies)
tests/      72 tests
deploy/huggingface/   optional: files for a Hugging Face Docker Space (needs a paid plan). The live demo runs on Render from the root Dockerfile
```

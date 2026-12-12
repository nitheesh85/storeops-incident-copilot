import argparse
import json
import os

from . import evaluate as ev
from .pipeline import Copilot
from .seed import seed


def main(argv=None):
    p = argparse.ArgumentParser(prog="storeops", description="Store Operations Incident Copilot")
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("triage", help="triage one report and print the result")
    t.add_argument("text")
    t.add_argument("--store")
    sub.add_parser("evaluate", help="score the rules on the labelled set and write results/eval_results.md")
    s = sub.add_parser("serve", help="run the dashboard")
    s.add_argument("--port", type=int, default=int(os.environ.get("PORT", 7860)))
    s.add_argument("--host", default="127.0.0.1")
    args = p.parse_args(argv)

    if args.cmd == "triage":
        inc = Copilot().triage(args.text, store_id=args.store)
        keep = ("id", "store_id", "category_label", "priority_label", "confidence", "status", "team", "sla_due", "reasons", "triage_ms")
        print(json.dumps({k: inc[k] for k in keep}, indent=2))
        for a in inc["actions"]:
            print(f"- [{a['status']}] {a['title']} -> {a['to']}")
    elif args.cmd == "evaluate":
        res = ev.run()
        ev.write_report(res)
        print(json.dumps({k: v for k, v in res.items() if k not in ("errors", "per_category_f1")}, indent=2))
        if res["safety_recall"] < 1.0:
            raise SystemExit("FAIL: a safety-related report was not escalated: " + ", ".join(res["missed_safety"]))
    elif args.cmd == "serve":
        from .app import create_app
        create_app().run(host=args.host, port=args.port)

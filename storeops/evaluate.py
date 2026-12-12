"""Score the triage rules against a labelled set and write a results file.

Honest limit: the same author wrote the rules and the test set, so this shows
the system behaves as designed, not how it generalises to a real company's tickets.
"""
import json
import sys
from collections import Counter, defaultdict

from . import classifier, taxonomy

CATS = taxonomy.CATEGORIES + ["unknown"]


def run(path="data/eval_set.json"):
    data = json.load(open(path))
    rows = []
    for item in data:
        t = classifier.classify(item["text"])
        rows.append((item, t))
    n = len(rows)
    cat_ok = sum(1 for i, t in rows if t.category == i["category"])
    pri_exact = sum(1 for i, t in rows if t.priority == i["priority"])
    pri_within1 = sum(1 for i, t in rows if abs(t.priority - i["priority"]) <= 1)
    safety_items = [(i, t) for i, t in rows if i["safety"]]
    safety_recall = sum(1 for i, t in safety_items if t.safety_critical) / len(safety_items)
    safety_false = sum(1 for i, t in rows if t.safety_critical and not i["safety"])
    routed = sum(1 for i, t in rows if taxonomy.TEAMS.get(t.category, {}).get("name") == taxonomy.TEAMS.get(i["category"], {}).get("name"))
    # worst failure: a safety-related report that would NOT be escalated
    missed_safety = [i["id"] for i, t in safety_items if not t.safety_critical]
    # f1 per category
    tp, fp, fn = Counter(), Counter(), Counter()
    for i, t in rows:
        if t.category == i["category"]:
            tp[t.category] += 1
        else:
            fp[t.category] += 1
            fn[i["category"]] += 1
    f1s = {}
    for c in CATS:
        p = tp[c] / (tp[c] + fp[c]) if tp[c] + fp[c] else 0.0
        r = tp[c] / (tp[c] + fn[c]) if tp[c] + fn[c] else 0.0
        f1s[c] = round(2 * p * r / (p + r), 3) if p + r else 0.0
    present = [c for c in CATS if any(i["category"] == c for i, _ in rows)]
    macro = round(sum(f1s[c] for c in present) / len(present), 3)
    errors = [(i["id"], i["text"], i["category"], t.category, i["priority"], t.priority) for i, t in rows if t.category != i["category"] or t.priority != i["priority"]]
    return {
        "n": n, "category_accuracy": round(cat_ok / n, 3), "macro_f1": macro, "priority_exact": round(pri_exact / n, 3),
        "priority_within_1": round(pri_within1 / n, 3), "safety_recall": round(safety_recall, 3),
        "safety_false_alarms": safety_false, "routing_accuracy": round(routed / n, 3),
        "missed_safety": missed_safety, "per_category_f1": f1s, "errors": errors,
    }


def write_report(res, path="results/eval_results.md"):
    lines = [
        "# Evaluation results", "",
        f"Labelled reports: **{res['n']}** (data/eval_set.json)", "",
        "| Metric | Result |", "|---|---|",
        f"| Category accuracy | {res['category_accuracy']:.1%} |",
        f"| Macro F1 | {res['macro_f1']:.3f} |",
        f"| Priority exact match | {res['priority_exact']:.1%} |",
        f"| Priority within one level | {res['priority_within_1']:.1%} |",
        f"| Safety recall (must be 100%) | {res['safety_recall']:.1%} |",
        f"| Safety false alarms | {res['safety_false_alarms']} |",
        f"| Routed to the right team | {res['routing_accuracy']:.1%} |", "",
        "## Per-category F1", "", "| Category | F1 |", "|---|---|",
    ]
    lines += [f"| {c} | {v} |" for c, v in res["per_category_f1"].items()]
    lines += ["", "## Misses", ""]
    if res["errors"]:
        lines += ["| ID | Report | Expected | Got | Priority exp/got |", "|---|---|---|---|---|"]
        lines += [f"| {e[0]} | {e[1]} | {e[2]} | {e[3]} | {e[4]}/{e[5]} |" for e in res["errors"]]
    else:
        lines.append("None.")
    lines += ["", "## Read this before quoting the numbers", "",
              "The same person wrote the rules and this test set, so the scores show the rules behave as designed. "
              "They do not predict accuracy on a real company's tickets. The safety rule is deliberately tuned to over-escalate "
              "rather than miss a case. A real rollout would start with a shadow period where people triage and the copilot's "
              "answers are only compared."]
    open(path, "w").write("\n".join(lines) + "\n")


if __name__ == "__main__":
    r = run()
    write_report(r)
    print({k: v for k, v in r.items() if k not in ("errors", "per_category_f1")})
    for e in r["errors"]:
        print(e)

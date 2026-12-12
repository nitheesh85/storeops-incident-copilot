"""Dashboard numbers and the hours-saved model.

What is MEASURED: counts, rates, triage latency and SLA status from the data.
What is MODELLED: the time a person would have spent, which depends on the
assumptions below. They are shown on the dashboard and can be changed.
"""
import statistics
from collections import Counter

from . import taxonomy
from .storage import iso, parse, utcnow

DEFAULT_ASSUMPTIONS = {
    "manual_minutes": 6.0,      # read the report, classify, find the runbook, route, notify: done by hand
    "review_minutes": 4.0,      # a person reviewing a case the copilot flagged (already prefilled)
    "auto_minutes": 1.0,        # a glance at a case the copilot handled
    "hourly_cost": 25.0,        # loaded hourly cost of the person doing triage (USD)
}


def needed_person(inc):
    """True if a person had to look at this incident at any point."""
    return (
        inc["safety_critical"]
        or inc["classified_by"].startswith("reviewer")
        or any(a["requires_approval"] or a["type"] == "human_triage" for a in inc["actions"])
    )


def hours_saved(total, human, assumptions=None):
    a = {**DEFAULT_ASSUMPTIONS, **(assumptions or {})}
    manual = total * a["manual_minutes"]
    with_copilot = human * a["review_minutes"] + (total - human) * a["auto_minutes"]
    saved_minutes = max(0.0, manual - with_copilot)
    return {
        "manual_hours": round(manual / 60, 1),
        "with_copilot_hours": round(with_copilot / 60, 1),
        "hours_saved": round(saved_minutes / 60, 1),
        "percent_saved": round(100 * saved_minutes / manual, 1) if manual else 0.0,
        "cost_saved": round(saved_minutes / 60 * a["hourly_cost"], 2),
        "assumptions": a,
    }


def projection(stores, incidents_per_store_week, human_rate, assumptions=None, weeks=52):
    """Scale to a chain: a what-if, not a measurement."""
    total = stores * incidents_per_store_week * weeks
    result = hours_saved(total, total * human_rate, assumptions)
    result.update({"stores": stores, "incidents_per_year": int(total), "human_rate": round(human_rate, 3)})
    return result


def summary(repo, now=None, assumptions=None):
    now = now or utcnow()
    incidents = [i for i in repo.all() if not i["duplicate_of"]]
    linked = [i for i in repo.all() if i["duplicate_of"]]
    total = len(incidents)
    by_cat = Counter(i["category"] for i in incidents)
    by_pri = Counter(i["priority"] for i in incidents)
    by_status = Counter(i["status"] for i in incidents)
    human = sum(1 for i in incidents if needed_person(i))
    auto = total - human
    guided = sum(1 for i in incidents if i["guidance"])
    self_resolved = sum(1 for i in incidents if i["self_resolved"])
    open_ = [i for i in incidents if i["status"] != "resolved"]
    breached = [i for i in open_ if parse(i["sla_due"]) < now]
    at_risk = [i for i in open_ if now <= parse(i["sla_due"]) and (parse(i["sla_due"]) - now).total_seconds() < 0.25 * taxonomy.SLA_MINUTES[i["priority"]] * 60]
    latencies = [i["triage_ms"] for i in incidents if "triage_ms" in i]
    daily = Counter(i["created_at"][:10] for i in incidents)
    respond = [(parse(i["first_response_at"]) - parse(i["created_at"])).total_seconds() / 60 for i in incidents if i["first_response_at"]]
    respond_human = [(parse(i["first_response_at"]) - parse(i["created_at"])).total_seconds() / 60 for i in incidents if i["first_response_at"] and needed_person(i)]
    human_rate = human / total if total else 0.0
    return {
        "generated_at": iso(now),
        "total": total,
        "duplicates_linked": len(linked),
        "open": len(open_),
        "open_p1": sum(1 for i in open_ if i["priority"] == 1),
        "systemic_open": len({i["group"] for i in open_ if i["systemic"] and i["group"]}),
        "by_category": {k: by_cat.get(k, 0) for k in taxonomy.CATEGORIES + ["unknown"] if by_cat.get(k, 0)},
        "by_priority": {str(p): by_pri.get(p, 0) for p in (1, 2, 3, 4)},
        "by_status": dict(by_status),
        "auto_handled": auto,
        "auto_rate": round(auto / total, 3) if total else 0.0,
        "human_rate": round(human_rate, 3),
        "guided": guided,
        "self_resolved": self_resolved,
        "sla_breached": len(breached),
        "sla_at_risk": len(at_risk),
        "median_triage_ms": round(statistics.median(latencies), 2) if latencies else None,
        "median_first_response_min": round(statistics.median(respond), 2) if respond else None,
        "median_first_response_min_human": round(statistics.median(respond_human), 2) if respond_human else None,
        "daily": dict(sorted(daily.items())),
        "savings": hours_saved(total, human, assumptions),
        "projection": projection(1000, 2.0, human_rate, assumptions) if total else None,
    }

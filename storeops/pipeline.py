"""The triage pipeline: report text in, a routed and explained incident out.

    clean + redact -> classify -> find runbook -> check duplicates and outages
    -> plan actions -> approval gate -> save + audit
"""
import re
import time
from datetime import timedelta

from . import classifier, entities, llm, taxonomy
from .knowledge import KnowledgeBase
from .storage import Repository, iso, parse, utcnow

MAX_CHARS = 2000


class InvalidReport(ValueError):
    pass


def clean(text):
    if not isinstance(text, str):
        raise InvalidReport("report text must be a string")
    text = re.sub(r"[\x00-\x08\x0b-\x1f\x7f]", " ", text).strip()
    text = re.sub(r"\s+", " ", text)
    if len(text) < 5:
        raise InvalidReport("report is too short to triage")
    if len(text) > MAX_CHARS:
        raise InvalidReport(f"report is longer than {MAX_CHARS} characters")
    return entities.redact_pii(text)


class Copilot:
    def __init__(self, repo=None, kb=None, runbook_dir="data/runbooks", use_llm=False):
        self.repo = repo or Repository()
        self.kb = kb or KnowledgeBase(runbook_dir)
        self.use_llm = use_llm

    # ------------------------------------------------------------------
    def triage(self, text, store_id=None, reporter=None, now=None):
        started = time.perf_counter()
        now = now or utcnow()
        text = clean(text)
        result = classifier.classify(text)
        store = (str(store_id).zfill(4) if store_id else None) or entities.extract_store(text)

        source = "rules"
        if self.use_llm and not result.safety_critical and result.confidence < 0.6:
            suggestion = llm.suggest_category(text)
            if suggestion and suggestion != result.category:
                result.reasons.append(f"rules were unsure; Claude suggested {suggestion}")
                result.category, result.confidence, source = suggestion, 0.6, "llm"
                result.priority = taxonomy.BASE_PRIORITY[suggestion]

        category = result.category
        inc = {
            "id": self.repo.next_id(),
            "created_at": iso(now),
            "store_id": store,
            "reporter": reporter or "store team",
            "text": text,
            "category": category,
            "category_label": taxonomy.CATEGORY_LABELS.get(category, "Unclassified"),
            "related": result.related,
            "priority": result.priority,
            "priority_label": taxonomy.PRIORITY_LABELS[result.priority],
            "confidence": result.confidence,
            "classified_by": source,
            "safety_critical": result.safety_critical,
            "revenue_impact": result.revenue_impact,
            "assets": result.assets,
            "temperature_c": result.temperature_c,
            "reasons": result.reasons,
            "team": taxonomy.TEAMS[category]["name"] if category in taxonomy.TEAMS else "Store Operations Desk",
            "sla_due": iso(now + timedelta(minutes=taxonomy.SLA_MINUTES[result.priority])),
            "first_response_at": None,
            "resolved_at": None,
            "self_resolved": False,
            "duplicate_of": None,
            "systemic": False,
            "group": None,
            "guidance": None,
            "actions": [],
        }

        needs_review = category == "unknown" or (result.confidence < taxonomy.MIN_CONFIDENCE and not result.safety_critical)
        if needs_review:
            inc["reasons"].append("confidence is low: a person chooses the category")

        # Runbook guidance, never for safety incidents (emergency services come first).
        if not needs_review and not result.safety_critical:
            guidance = self.kb.guidance_for(text)
            if guidance and guidance["score"] >= taxonomy.MIN_RUNBOOK_SCORE:
                inc["guidance"] = guidance

        self._link_duplicates_and_outages(inc, now)
        self._plan_actions(inc, needs_review, now)
        inc["triage_ms"] = round((time.perf_counter() - started) * 1000, 2)
        self.repo.save(inc)
        self.repo.audit(inc["id"], "triaged", "copilot", {"category": category, "priority": inc["priority"], "status": inc["status"]}, now)
        for a in inc["actions"]:
            if a["status"] == "executed":
                self.repo.audit(inc["id"], "action_executed", "copilot", {"action": a["type"]}, now)
        return inc

    # ------------------------------------------------------------------
    def _link_duplicates_and_outages(self, inc, now):
        window = iso(now - timedelta(minutes=max(taxonomy.DUPLICATE_WINDOW_MINUTES, taxonomy.STORM_WINDOW_MINUTES)))
        recent = [r for r in self.repo.since(window) if r["status"] not in ("resolved",)]
        cat = inc["category"]
        if cat == "unknown":
            return
        for r in recent:
            same_asset = set(r["assets"]) & set(inc["assets"]) or (not r["assets"] and not inc["assets"])
            age = (now - parse(r["created_at"])).total_seconds() / 60
            if r["store_id"] and r["store_id"] == inc["store_id"] and r["category"] == cat and same_asset \
                    and age <= taxonomy.DUPLICATE_WINDOW_MINUTES and not r["duplicate_of"]:
                inc["duplicate_of"] = r["id"]
                inc["reasons"].append(f"same store, category and asset as {r['id']}: linked as a duplicate")
                return
        group = [r for r in recent if r["category"] == cat and not r["duplicate_of"] and r["store_id"] and r["store_id"] != inc["store_id"]
                 and (now - parse(r["created_at"])).total_seconds() / 60 <= taxonomy.STORM_WINDOW_MINUTES]
        stores = {r["store_id"] for r in group} | ({inc["store_id"]} if inc["store_id"] else set())
        if len(stores) >= taxonomy.STORM_MIN_STORES:
            existing = next((r["group"] for r in group if r.get("group")), None)
            inc["group"] = existing or group[0]["id"]
            inc["systemic"] = True
            inc["reasons"].append(f"{len(stores)} stores reported {inc['category_label'].lower()} problems within {taxonomy.STORM_WINDOW_MINUTES} minutes: probable systemic issue")
            inc["_first_in_group"] = existing is None
            if existing is None:  # tag the earlier reports so the dashboard shows one outage
                for r in group:
                    r["systemic"], r["group"] = True, inc["group"]
                    self.repo.save(r)

    # ------------------------------------------------------------------
    def _plan_actions(self, inc, needs_review, now):
        actions = []

        def add(kind, title, to, body, approval=False, cost=None):
            actions.append({
                "id": f"A{len(actions) + 1}", "type": kind, "title": title, "to": to, "body": body,
                "requires_approval": approval, "cost_estimate": cost,
                "status": "pending_approval" if approval else "executed",
                "decided_by": None, "decided_at": None,
            })

        ref = f"{inc['id']} (store {inc['store_id'] or 'unknown'}, {inc['priority_label']})"
        summary = f"{ref}: {inc['text']}"
        team = inc["team"]
        cat = inc["category"]
        first_in_group = inc.pop("_first_in_group", False)

        if inc["duplicate_of"]:
            inc["status"] = "linked"
        elif needs_review:
            add("human_triage", "Needs a person to choose the category", "Store Operations Desk", summary)
            inc["status"] = "needs_review"
        elif inc["safety_critical"]:
            add("notify_on_call", f"Notify {team} immediately", team,
                f"{summary}\nA person must take ownership. If anyone is in danger, call emergency services first.")
            inc["status"] = "escalated"
        else:
            if inc["guidance"]:
                g = inc["guidance"]
                steps = "\n".join(f"{i}. {s}" for i, s in enumerate(g["steps"], 1))
                add("send_guidance", "Send safe first steps to the store", f"Store {inc['store_id'] or ''}".strip(),
                    f"Safe checks from '{g['runbook']}':\n{steps}\nEscalate when: {g['escalate_when']}")
            kind = taxonomy.TEAMS[cat]["kind"]
            if kind == "vendor" and inc["priority"] <= 3:
                cost = taxonomy.VENDOR_COST_ESTIMATE.get(cat)
                add("dispatch_vendor", f"Dispatch {team}", team, f"{summary}\nEstimated callout cost: {cost}.", approval=True, cost=cost)
            else:
                add("create_work_order", f"Create work order for {team}", team, summary)
            if inc["related"]:
                names = ", ".join(taxonomy.CATEGORY_LABELS[c] for c in inc["related"])
                actions[-1]["body"] += f"\nAlso touches: {names}."
            inc["status"] = "guided" if inc["guidance"] else "triaged"

        if inc["systemic"] and first_in_group:
            add("notify_regional", "Warn the regional manager of a probable outage", "Regional Manager (on-call)",
                f"Several stores report {inc['category_label'].lower()} problems at once. Latest: {summary}", approval=True)
        if any(a["status"] == "pending_approval" for a in actions) and inc["status"] in ("guided", "triaged"):
            inc["status"] = "awaiting_approval"

        inc["actions"] = actions
        for a in actions:
            if a["status"] == "executed":
                self.deliver(inc, a, "copilot", now)
        if any(a["status"] == "executed" for a in actions) and not inc["first_response_at"]:
            inc["first_response_at"] = iso(now)

    def deliver(self, inc, action, actor, now=None):
        """Write a DRAFT to the outbox. Real integrations (Teams, ServiceNow, Jira) plug in here."""
        self.repo.outbox_add(inc["id"], action["type"], action["to"], action["title"],
                             "DRAFT, NOT SENT\n" + action["body"], now)

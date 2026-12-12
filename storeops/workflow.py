"""Human decisions: approve or reject actions, give feedback, correct, resolve."""
from datetime import timedelta

from . import taxonomy
from .storage import iso, parse, utcnow


class WorkflowError(ValueError):
    pass


def _load(copilot, incident_id):
    inc = copilot.repo.get(incident_id)
    if not inc:
        raise WorkflowError(f"unknown incident {incident_id}")
    return inc


def _refresh_status(inc):
    if inc["status"] in ("resolved", "linked"):
        return
    pending = any(a["status"] == "pending_approval" for a in inc["actions"])
    if pending:
        inc["status"] = "awaiting_approval"
    elif inc["status"] == "awaiting_approval":
        inc["status"] = "guided" if inc["guidance"] else "in_progress"


def decide(copilot, incident_id, action_id, approve, who, now=None):
    now = now or utcnow()
    if not who or not who.strip():
        raise WorkflowError("an approver name is required")
    inc = _load(copilot, incident_id)
    action = next((a for a in inc["actions"] if a["id"] == action_id), None)
    if not action:
        raise WorkflowError(f"unknown action {action_id}")
    if action["status"] != "pending_approval":
        raise WorkflowError(f"action {action_id} is already {action['status']}")
    action["status"] = "executed" if approve else "rejected"
    action["decided_by"], action["decided_at"] = who.strip(), iso(now)
    if approve:
        copilot.deliver(inc, action, who, now)
        inc["first_response_at"] = inc["first_response_at"] or iso(now)
    _refresh_status(inc)
    copilot.repo.save(inc)
    copilot.repo.audit(incident_id, "action_approved" if approve else "action_rejected", who.strip(), {"action": action["type"]}, now)
    return inc


def feedback(copilot, incident_id, worked, who="store team", now=None):
    """The store says whether the safe first steps fixed it."""
    now = now or utcnow()
    inc = _load(copilot, incident_id)
    if inc["status"] == "resolved":
        raise WorkflowError("incident is already resolved")
    if worked:
        inc["status"], inc["resolved_at"], inc["self_resolved"] = "resolved", iso(now), True
        copilot.repo.audit(incident_id, "self_resolved", who, {}, now)
    else:
        copilot.repo.audit(incident_id, "guidance_failed", who, {}, now)
        if inc["status"] == "guided":
            inc["status"] = "in_progress"
        if not any(a["type"] in ("dispatch_vendor", "create_work_order", "notify_on_call") for a in inc["actions"]):
            team = inc["team"]
            inc["actions"].append({
                "id": f"A{len(inc['actions']) + 1}", "type": "create_work_order", "title": f"Create work order for {team}",
                "to": team, "body": f"{inc['id']}: first steps did not fix it. {inc['text']}", "requires_approval": False,
                "cost_estimate": None, "status": "executed", "decided_by": None, "decided_at": None})
            copilot.deliver(inc, inc["actions"][-1], "copilot", now)
    copilot.repo.save(inc)
    return inc


def correct(copilot, incident_id, category, who, now=None):
    """A person fixes the category. The incident is re-planned with that decision."""
    now = now or utcnow()
    if category not in taxonomy.CATEGORIES:
        raise WorkflowError(f"category must be one of {', '.join(taxonomy.CATEGORIES)}")
    if not who or not who.strip():
        raise WorkflowError("a reviewer name is required")
    inc = _load(copilot, incident_id)
    old = inc["category"]
    inc["category"], inc["category_label"] = category, taxonomy.CATEGORY_LABELS[category]
    inc["team"] = taxonomy.TEAMS[category]["name"]
    inc["priority"] = min(inc["priority"], taxonomy.BASE_PRIORITY[category]) if inc["status"] == "needs_review" else inc["priority"]
    inc["priority_label"] = taxonomy.PRIORITY_LABELS[inc["priority"]]
    inc["confidence"] = 1.0
    inc["classified_by"] = f"reviewer:{who.strip()}"
    inc["reasons"].append(f"{who.strip()} set the category to {category} (was {old})")
    inc["guidance"] = None if (category == "safety" or inc["safety_critical"]) else copilot.kb.guidance_for(inc["text"])
    if inc["guidance"] and inc["guidance"]["score"] < taxonomy.MIN_RUNBOOK_SCORE:
        inc["guidance"] = None
    inc["actions"] = []
    inc["status"] = "triaged"
    inc["sla_due"] = iso(parse(inc["created_at"]) + timedelta(minutes=taxonomy.SLA_MINUTES[inc["priority"]]))
    copilot._plan_actions(inc, False, now)
    copilot.repo.save(inc)
    copilot.repo.audit(incident_id, "category_corrected", who.strip(), {"from": old, "to": category}, now)
    return inc


def resolve(copilot, incident_id, who, now=None):
    now = now or utcnow()
    if not who or not who.strip():
        raise WorkflowError("a name is required")
    inc = _load(copilot, incident_id)
    inc["status"], inc["resolved_at"] = "resolved", iso(now)
    copilot.repo.save(inc)
    copilot.repo.audit(incident_id, "resolved", who.strip(), {}, now)
    return inc


def acknowledge(copilot, incident_id, who, now=None):
    """A person takes ownership of an escalated incident."""
    now = now or utcnow()
    if not who or not who.strip():
        raise WorkflowError("a name is required")
    inc = _load(copilot, incident_id)
    if inc["status"] != "escalated":
        raise WorkflowError("only escalated incidents can be acknowledged")
    inc["status"] = "in_progress"
    inc["first_response_at"] = inc["first_response_at"] or iso(now)
    copilot.repo.save(inc)
    copilot.repo.audit(incident_id, "acknowledged", who.strip(), {}, now)
    return inc

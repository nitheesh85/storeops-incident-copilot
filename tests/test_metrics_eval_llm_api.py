import os

import pytest

from storeops import evaluate, llm, metrics
from storeops.app import create_app
from storeops.seed import seed

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_hours_saved_arithmetic():
    r = metrics.hours_saved(600, 150, {"manual_minutes": 6, "review_minutes": 4, "auto_minutes": 1, "hourly_cost": 30})
    # manual 3600 min; copilot 150*4 + 450*1 = 1050 min; saved 2550 min = 42.5 h
    assert r["hours_saved"] == 42.5 and r["cost_saved"] == 1275.0 and r["manual_hours"] == 60.0


def test_savings_never_negative():
    assert metrics.hours_saved(10, 10, {"manual_minutes": 1, "review_minutes": 30})["hours_saved"] == 0.0


def test_projection_scales_with_stores():
    a, b = metrics.projection(100, 2, 0.3), metrics.projection(200, 2, 0.3)
    assert b["hours_saved"] == pytest.approx(2 * a["hours_saved"], rel=0.01)


def test_seed_is_deterministic_and_has_an_outage(copilot, now):
    n = seed(copilot, now=now)
    assert n > 200
    m = metrics.summary(copilot.repo, now=now)
    assert m["systemic_open"] >= 1 and 0 < m["human_rate"] < 1
    other = type(copilot)(runbook_dir=copilot.kb.__dict__.get("dir", os.path.join(ROOT, "data", "runbooks")))
    assert seed(other, now=now) == n


def test_metrics_shape(copilot, now):
    seed(copilot, now=now)
    m = metrics.summary(copilot.repo, now=now)
    assert m["total"] == sum(m["by_category"].values())
    assert m["savings"]["hours_saved"] > 0 and m["median_triage_ms"] < 100


# evaluation gates ----------------------------------------------------------
def test_eval_thresholds():
    r = evaluate.run(os.path.join(ROOT, "data", "eval_set.json"))
    assert r["safety_recall"] == 1.0, r["missed_safety"]
    assert r["category_accuracy"] >= 0.90
    assert r["priority_within_1"] >= 0.90
    assert r["n"] >= 70


# llm ---------------------------------------------------------------------------
class FakeResp:
    def __init__(self, text):
        self.text = text

    def raise_for_status(self):
        pass

    def json(self):
        return {"content": [{"text": self.text}]}


def test_llm_valid_answer():
    assert llm.suggest_category("x", api_key="k", post=lambda *a, **k: FakeResp('{"category": "supply"}')) == "supply"


@pytest.mark.parametrize("text", ['{"category": "hack"}', "not json", '{"x": 1}'])
def test_llm_invalid_answers_ignored(text):
    assert llm.suggest_category("x", api_key="k", post=lambda *a, **k: FakeResp(text)) is None


def test_llm_errors_and_missing_key_are_safe(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("network")
    assert llm.suggest_category("x", api_key="k", post=boom) is None
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm.suggest_category("x") is None


def test_llm_cannot_lower_a_safety_flag(copilot, now, monkeypatch):
    monkeypatch.setattr(llm, "suggest_category", lambda *a, **k: "supply")
    copilot.use_llm = True
    inc = copilot.triage("Smell of gas near the oven", now=now)
    assert inc["category"] == "safety" and inc["priority"] == 1


def test_llm_used_only_when_rules_unsure(copilot, now, monkeypatch):
    called = []
    monkeypatch.setattr(llm, "suggest_category", lambda *a, **k: called.append(1) or "supply")
    copilot.use_llm = True
    copilot.triage("Espresso machine is leaking and the steam wand stopped working", now=now)
    assert not called


# api ---------------------------------------------------------------------------
@pytest.fixture
def client():
    return create_app(seed_on_start=False).test_client()


def test_health_and_index(client):
    assert client.get("/health").json["status"] == "ok"
    assert client.get("/").status_code == 200


def test_api_triage_and_fetch(client):
    r = client.post("/api/incidents", json={"text": "Espresso machine at store 114 is leaking"})
    assert r.status_code == 201
    got = client.get(f"/api/incidents/{r.json['id']}")
    assert got.status_code == 200 and got.json["audit"]


def test_api_validation(client):
    assert client.post("/api/incidents", json={"text": ""}).status_code == 400
    assert client.post("/api/incidents", data="not json", content_type="text/plain").status_code == 400
    assert client.get("/api/incidents/INC-99999").status_code == 404
    assert client.post("/api/incidents/INC-1/feedback", json={"worked": "yes"}).status_code == 400
    assert client.post("/api/incidents/INC-1/actions/A1/explode").status_code == 404
    assert client.get("/api/projection?stores=abc").status_code == 400
    assert client.get("/api/projection?stores=0").status_code == 400


def test_api_approve_flow(client):
    inc = client.post("/api/incidents", json={"text": "Espresso machine leaking at store 114"}).json
    assert client.post(f"/api/incidents/{inc['id']}/actions/A2/approve", json={}).status_code == 400  # name required
    ok = client.post(f"/api/incidents/{inc['id']}/actions/A2/approve", json={"who": "Sam"})
    assert ok.status_code == 200 and ok.json["actions"][1]["status"] == "executed"
    assert client.post(f"/api/incidents/{inc['id']}/actions/A2/approve", json={"who": "Sam"}).status_code == 400


def test_api_output_is_escaped_by_the_ui_not_the_server(client):
    r = client.post("/api/incidents", json={"text": "<script>alert(1)</script> espresso machine leaking"})
    assert r.status_code == 201 and "script" in r.json["text"]   # stored as text; app.js escapes on render


def test_ui_escapes_output():
    js = open(os.path.join(ROOT, "static", "app.js")).read()
    assert "const esc=" in js and "innerHTML" in js and js.count("esc(") > 20


def test_metrics_and_seed_endpoints(client):
    assert client.post("/api/seed").json["incidents"] > 200
    m = client.get("/api/metrics?manual_minutes=10").json
    assert m["savings"]["assumptions"]["manual_minutes"] == 10
    assert client.get("/api/outbox").status_code == 200

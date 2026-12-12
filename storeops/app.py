"""Flask app: JSON API plus a single-page dashboard."""
import os

from flask import Flask, jsonify, render_template, request

from . import metrics, workflow
from .pipeline import Copilot, InvalidReport
from .seed import seed as seed_data
from .storage import Repository
from .taxonomy import CATEGORIES


def create_app(db_path=None, runbook_dir=None, seed_on_start=None):
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    db_path = db_path or os.environ.get("STOREOPS_DB", ":memory:")
    runbook_dir = runbook_dir or os.path.join(root, "data", "runbooks")
    copilot = Copilot(Repository(db_path), runbook_dir=runbook_dir, use_llm=bool(os.environ.get("ANTHROPIC_API_KEY")))
    if seed_on_start is None:
        seed_on_start = os.environ.get("STOREOPS_SEED", "1") == "1"
    if seed_on_start and copilot.repo.count() == 0:
        seed_data(copilot)

    app = Flask(__name__, template_folder=os.path.join(root, "templates"), static_folder=os.path.join(root, "static"))
    app.config["MAX_CONTENT_LENGTH"] = 64 * 1024
    app.copilot = copilot

    def err(message, code=400):
        return jsonify({"error": message}), code

    def body():
        data = request.get_json(silent=True)
        return data if isinstance(data, dict) else {}

    @app.get("/")
    def index():
        return render_template("index.html", categories=CATEGORIES)

    @app.get("/health")
    def health():
        return jsonify({"status": "ok", "incidents": copilot.repo.count(), "claude_enabled": copilot.use_llm})

    @app.post("/api/incidents")
    def create():
        data = body()
        try:
            inc = copilot.triage(data.get("text"), store_id=data.get("store_id") or None, reporter=data.get("reporter"))
        except InvalidReport as e:
            return err(str(e))
        return jsonify(inc), 201

    @app.get("/api/incidents")
    def list_incidents():
        status = request.args.get("status")
        items = copilot.repo.list(status=status or None)
        for key in ("category", "priority"):
            val = request.args.get(key)
            if val:
                items = [i for i in items if str(i[key]) == val]
        return jsonify(items[:150])

    @app.get("/api/incidents/<incident_id>")
    def get_incident(incident_id):
        inc = copilot.repo.get(incident_id)
        if not inc:
            return err("not found", 404)
        inc["audit"] = copilot.repo.audit_for(incident_id)
        return jsonify(inc)

    def guarded(fn):
        try:
            return jsonify(fn())
        except workflow.WorkflowError as e:
            msg = str(e)
            return err(msg, 404 if msg.startswith("unknown incident") else 400)

    @app.post("/api/incidents/<incident_id>/actions/<action_id>/<verb>")
    def decide(incident_id, action_id, verb):
        if verb not in ("approve", "reject"):
            return err("verb must be approve or reject", 404)
        return guarded(lambda: workflow.decide(copilot, incident_id, action_id, verb == "approve", body().get("who", "")))

    @app.post("/api/incidents/<incident_id>/feedback")
    def feedback(incident_id):
        worked = body().get("worked")
        if not isinstance(worked, bool):
            return err("worked must be true or false")
        return guarded(lambda: workflow.feedback(copilot, incident_id, worked))

    @app.post("/api/incidents/<incident_id>/category")
    def correct(incident_id):
        return guarded(lambda: workflow.correct(copilot, incident_id, body().get("category"), body().get("who", "")))

    @app.post("/api/incidents/<incident_id>/resolve")
    def resolve(incident_id):
        return guarded(lambda: workflow.resolve(copilot, incident_id, body().get("who", "")))

    @app.post("/api/incidents/<incident_id>/acknowledge")
    def acknowledge(incident_id):
        return guarded(lambda: workflow.acknowledge(copilot, incident_id, body().get("who", "")))

    def read_assumptions():
        out = {}
        for k in metrics.DEFAULT_ASSUMPTIONS:
            raw = request.args.get(k)
            if raw is not None:
                try:
                    val = float(raw)
                except ValueError:
                    continue
                if 0 <= val <= 10000:
                    out[k] = val
        return out

    @app.get("/api/metrics")
    def get_metrics():
        return jsonify(metrics.summary(copilot.repo, assumptions=read_assumptions()))

    @app.get("/api/projection")
    def get_projection():
        try:
            stores = int(request.args.get("stores", 1000))
            per_week = float(request.args.get("per_store_week", 2))
            human = float(request.args.get("human_rate", 0.25))
        except ValueError:
            return err("stores, per_store_week and human_rate must be numbers")
        if not (1 <= stores <= 100000 and 0 <= per_week <= 1000 and 0 <= human <= 1):
            return err("value out of range")
        return jsonify(metrics.projection(stores, per_week, human, read_assumptions()))

    @app.get("/api/outbox")
    def outbox():
        return jsonify(copilot.repo.outbox_list())

    @app.post("/api/seed")
    def reseed():
        copilot.repo.clear()
        return jsonify({"incidents": seed_data(copilot)})

    return app

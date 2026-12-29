"""A small notes API with health checks and Prometheus metrics."""
import time

from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, Response, g, jsonify, request
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Histogram, generate_latest
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db import Note, make_engine


def create_app(engine=None):
    app = Flask(__name__)
    engine = engine or make_engine()
    registry = CollectorRegistry()
    seconds = Histogram(
        "http_request_seconds", "Time taken by each request",
        ["method", "route", "status"], registry=registry,
    )

    @app.before_request
    def start_timer():
        g.start = time.perf_counter()

    @app.after_request
    def record(response):
        # The route pattern, not the address, so random addresses cannot create endless metrics.
        route = request.url_rule.rule if request.url_rule else "unknown"
        seconds.labels(request.method, route, response.status_code).observe(time.perf_counter() - g.start)
        return response

    @app.get("/notes")
    def list_notes():
        with Session(engine) as session:
            notes = session.scalars(select(Note).order_by(Note.id.desc()).limit(100))
            return jsonify([{"id": n.id, "text": n.text} for n in notes])

    @app.post("/notes")
    def add_note():
        body = request.get_json(silent=True)
        value = body.get("text") if isinstance(body, dict) else None
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 500:
            return jsonify(error="Send JSON with a text of 1 to 500 characters."), 400
        with Session(engine) as session:
            note = Note(text=value.strip())
            session.add(note)
            session.commit()
            return jsonify(id=note.id, text=note.text), 201

    @app.get("/healthz")
    def healthz():
        """Is the process running? Never checks the database: a restart would not fix that."""
        return jsonify(status="ok")

    @app.get("/readyz")
    def readyz():
        """Can this pod serve requests? If not, Kubernetes sends it no traffic."""
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            return jsonify(status="ready")
        except (SQLAlchemyError, ClientError, BotoCoreError):
            app.logger.exception("Database is not reachable")
            return jsonify(status="database unavailable"), 503

    @app.get("/metrics")
    def metrics():
        return Response(generate_latest(registry), content_type=CONTENT_TYPE_LATEST)

    return app

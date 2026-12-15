"""Flask application and REST API for SKYSAFE ATC."""

from __future__ import annotations

from typing import Any

from flask import Flask, jsonify, render_template, request

from config import (
    DIRECTION_ARRIVAL,
    EMERGENCY_MEDICAL,
    PRIORITY_EMERGENCY,
    PRIORITY_NORMAL,
    STATUS_SCHEDULED,
    STATUS_WAITING_LANDING,
)
from dsa.bst_ds import ScheduleBST
from dsa.flight_registry import FlightRegistry
from dsa.priority_queue import LandingPriorityQueue
from dsa.queue_ds import AirportQueue
from dsa.stack_ds import UndoStack
from models.aircraft import Aircraft
from services.simulation import SimulationEngine


def create_app(engine: SimulationEngine | None = None) -> Flask:
    """Create and configure the Flask application instance."""
    app = Flask(__name__)
    sim = engine or SimulationEngine()
    app.config["SIM_ENGINE"] = sim

    def _json_body() -> dict[str, Any]:
        return request.get_json(silent=True) or {}

    @app.errorhandler(KeyError)
    def handle_not_found(exc: KeyError):
        msg = exc.args[0] if exc.args else str(exc)
        return jsonify({"error": str(msg)}), 404

    @app.errorhandler(ValueError)
    def handle_bad_request(exc: ValueError):
        return jsonify({"error": str(exc)}), 400

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/api/state")
    def get_state():
        return jsonify(sim.get_state())

    return app


app = create_app()

if __name__ == "__main__":
    app.run(debug=True, host="127.0.0.1", port=5000)

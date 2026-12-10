"""Saans: Lahore street-level air. Hugging Face Space entry point.

Serves the static front end and a small JSON API:
  GET  /api/live       latest Punjab EPA station readings (cached for 10 minutes)
  POST /api/subscribe  placeholder; alerts are not open yet and nothing is stored
"""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

import epa

ROOT = Path(__file__).parent
STATIC = ROOT / "static"
SNAPSHOT = STATIC / "data" / "stations_snapshot.json"
TTL_SECONDS = 600

app = FastAPI(title="Saans: Lahore street-level air", docs_url=None, redoc_url=None)

_cache: dict = {"data": None, "at": 0.0}
_lock = threading.Lock()


def _snapshot() -> dict:
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    data["source"] = "snapshot"
    return data


@app.get("/api/live")
def live():
    with _lock:
        fresh = _cache["data"] is not None and time.time() - _cache["at"] < TTL_SECONDS
        if not fresh:
            try:
                _cache["data"] = epa.fetch()
                _cache["at"] = time.time()
            except Exception:  # network error or layout change: serve last good copy
                if _cache["data"] is None:
                    return JSONResponse(_snapshot(), headers={"Cache-Control": "no-store"})
                stale = dict(_cache["data"], source="stale")
                return JSONResponse(stale, headers={"Cache-Control": "no-store"})
        return JSONResponse(_cache["data"], headers={"Cache-Control": "max-age=120"})


@app.post("/api/subscribe")
def subscribe():
    # Deliberately stores nothing until double opt-in and unsubscribe are in place.
    return JSONResponse(
        {"status": "not_open", "message": "Alerts open after the street-level model ships. Nothing was stored."},
        status_code=202,
    )


app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")

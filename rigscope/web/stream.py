"""/api/stream: the collector's snapshots as Server-Sent Events.

    event: hello   {"build": ...}        once per connection (reload trigger)
    event: stats   <same JSON as /api/stats>   on every new snapshot
    : keep-alive                         comment every ~15 s when nothing changed

Each open stream holds one server thread, so the number at once is capped by
``server.max_streams``; a refused client gets 503 and falls back to polling.
"""

import json

from flask import Blueprint, Response, jsonify

from . import current_rig
from .assets import build_id

bp = Blueprint("stream", __name__, url_prefix="/api")

KEEPALIVE_SECONDS = 15.0


def _event(name, data):
    return f"event: {name}\ndata: {json.dumps(data, separators=(',', ':'))}\n\n"


def events(rig, slot=None, keepalive=KEEPALIVE_SECONDS):
    """Generator of SSE frames for one client; ends when the client goes away.

    ``slot`` is the connection slot the view claimed; without one (tests,
    scripts) the generator claims its own when it starts.
    """
    collector = rig.collector
    slot = slot or collector.try_subscribe()
    if slot is None:
        return
    try:
        yield "retry: 3000\n" + _event("hello", {"build": build_id()})
        snap = collector.latest()
        seq = snap.get("seq", 0)
        yield _event("stats", dict(snap, action=rig.actions.snapshot()))
        while True:
            got = collector.wait(seq, keepalive)
            if got is None:
                if collector.stopped:
                    return                      # shutting down
                yield ": keep-alive\n\n"
                continue
            seq, snap = got
            yield _event("stats", dict(snap, action=rig.actions.snapshot()))
    finally:
        slot.release()


@bp.get("/stream")
def stream():
    rig = current_rig()
    slot = rig.collector.try_subscribe()
    if slot is None:
        return jsonify(error="too many live connections; poll /api/stats"), 503
    resp = Response(events(rig, slot), mimetype="text/event-stream",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
    resp.call_on_close(slot.release)     # also when the body is never iterated
    return resp

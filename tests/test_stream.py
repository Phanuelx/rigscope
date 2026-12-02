import json

from rigscope import create_app
from rigscope.web import stream


def frames(gen, n):
    out = []
    for chunk in gen:
        out.append(chunk)
        if len(out) == n:
            break
    return out


def parse(frame):
    event = data = None
    for line in frame.splitlines():
        if line.startswith("event: "):
            event = line[7:]
        elif line.startswith("data: "):
            data = json.loads(line[6:])
    return event, data


def test_stream_sends_hello_then_stats(rig):
    gen = stream.events(rig, keepalive=0.05)
    hello, first = frames(gen, 2)
    assert parse(hello)[0] == "hello" and parse(hello)[1]["build"]
    event, data = parse(first)
    assert event == "stats"
    assert data["gpus"] and "action" in data and data["seq"] >= 1
    assert rig.collector.subscribers == 1
    gen.close()                               # client went away
    assert rig.collector.subscribers == 0


def test_stream_pushes_new_snapshots(rig):
    gen = stream.events(rig, keepalive=0.05)
    frames(gen, 2)
    rig.collector.sample()
    event, data = parse(next(gen))
    assert event == "stats" and data["seq"] == 2
    gen.close()


def test_stream_keepalive_when_idle(rig):
    gen = stream.events(rig, keepalive=0.01)
    frames(gen, 2)
    assert next(gen).startswith(": keep-alive")
    gen.close()


def test_stream_endpoint_and_capacity(rig):
    client = create_app(testing=True, rig=rig).test_client()
    r = client.get("/api/stream", buffered=False)
    assert r.status_code == 200 and r.mimetype == "text/event-stream"
    assert r.headers["Cache-Control"] == "no-cache"
    first = next(r.response)
    assert b"event: hello" in (first if isinstance(first, bytes) else first.encode())
    r.close()

    rig.collector.max_streams = 0
    r = client.get("/api/stream")
    assert r.status_code == 503 and r.is_json

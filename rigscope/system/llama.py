"""llama.cpp server probe: /props for the loaded model, /metrics for load."""

import json
import os
import re
import urllib.request

METRIC_KEYS = ("tokens_predicted_total", "tokens_evaluated_total",
               "requests_processing", "requests_deferred")


def parse_metrics(text):
    metrics = {}
    for key in METRIC_KEYS:
        m = re.search(rf"^llamacpp:{key}\s+([0-9.e+]+)$", text, re.M)
        if m:
            try:
                metrics[key] = float(m.group(1))
            except ValueError:
                pass
    return metrics


class LlamaProbe:
    def __init__(self, timeout=1.5):
        self.timeout = timeout

    def _get(self, url):
        try:
            with urllib.request.urlopen(url, timeout=self.timeout) as r:
                return r.read().decode(errors="replace")
        except Exception:
            return None

    def probe(self, base):
        """{"health", "ctx", "model", "metrics"} for the server at ``base``."""
        props = None
        text = self._get(f"{base}/props")
        if text:
            try:
                props = json.loads(text)
            except ValueError:
                props = None
        if not isinstance(props, dict):
            props = None
        ctx = model = None
        if props:
            ctx = (props.get("default_generation_settings") or {}).get("n_ctx")
            model = os.path.basename(props.get("model_path") or "") or None
        metrics = parse_metrics(self._get(f"{base}/metrics") or "") if props else {}
        return {"health": bool(props), "ctx": ctx, "model": model, "metrics": metrics}

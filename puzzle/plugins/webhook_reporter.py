"""Reporter: POST dos eventos para uma URL (webhook/Slack/Discord n8n...).

Falhas de rede não derrubam o pipeline (regra dos reporters).
"""

import json
import sys
import urllib.request

from puzzle.core import Reporter


class WebhookReporter(Reporter):
    name = "webhook"
    description = "POST de cada evento para uma URL externa (falhas não fatais)"

    def __init__(self, url, timeout=10, headers=None):
        self.url = url
        self.timeout = timeout
        self.headers = {"Content-Type": "application/json", **(headers or {})}

    def report(self, event, payload):
        data = json.dumps({"event": event, "payload": payload}).encode()
        req = urllib.request.Request(self.url, data=data, headers=self.headers)
        try:
            urllib.request.urlopen(req, timeout=self.timeout).read()
        except OSError as exc:
            print(f"[reporter/webhook] falhou ({event}): {exc}", file=sys.stderr)


def register(registry):
    registry.register_reporter(WebhookReporter)

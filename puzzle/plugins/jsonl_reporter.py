"""Reporter: append dos eventos em JSONL (auditoria/observabilidade)."""

import json
import time

from puzzle.core import Reporter


class JsonlReporter(Reporter):
    name = "jsonl"
    description = "append de cada evento em uma linha JSON (auditoria)"

    def __init__(self, path="events.jsonl"):
        self.path = path

    def report(self, event, payload):
        record = {"ts": time.time(), "event": event, **payload}
        with open(self.path, "a") as f:
            f.write(json.dumps(record, default=str) + "\n")


def register(registry):
    registry.register_reporter(JsonlReporter)

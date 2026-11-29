"""Testes da arquitetura de extensões: descoberta, registro e pipeline."""

import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from puzzle.core import Engine, Pipeline, Registry
from puzzle.plugin_loader import discover
from puzzle.secp256k1 import pubkey_compressed, pubkey_point

PLANTED = 0xABCDEF123


def _user_plugin_source():
    return '''
from puzzle.core import Engine


class StaticEngine(Engine):
    """Engine de teste: devolve candidatas fixas configuradas."""
    name = "static"
    description = "engine fixa para testes"

    def run(self, target_info, start, end, options, progress=None):
        return {"candidates": list(options.get("candidates", [])),
                "stats": {"fixed": True}}


class CountingReporter:
    name = "counting"
    description = "acumula eventos em memória"

    def __init__(self):
        self.events = []

    def report(self, event, payload):
        self.events.append((event, payload))


def register(registry):
    registry.register_engine(StaticEngine)
    registry.register_reporter(CountingReporter)
'''


class DiscoveryTest(unittest.TestCase):

    def test_builtin_plugins_registered(self):
        registry = discover()
        listing = registry.listing()
        self.assertEqual(
            set(listing["engine"]),
            {"python", "stub", "kangaroo", "keyhunt"})
        self.assertEqual(set(listing["recon"]), {"blockstream", "mempool"})
        self.assertEqual(set(listing["reporter"]), {"console", "jsonl", "webhook"})

    def test_user_plugin_drop_in(self):
        # Um .py solto num diretório extra vira extensão imediatamente.
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "my_engine.py"), "w") as f:
                f.write(_user_plugin_source())
            registry = discover(extra_dirs=[tmp])
            self.assertIn("static", registry.listing()["engine"])
            self.assertIn("counting", registry.listing()["reporter"])

    def test_registry_unknown_extension_fails_loud(self):
        registry = Registry()
        with self.assertRaises(KeyError):
            registry.create("engine", "nao-existe")


class PipelineTest(unittest.TestCase):

    def _pipeline_with_user_plugin(self, candidates):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            with open(os.path.join(tmp, "my_engine.py"), "w") as f:
                f.write(_user_plugin_source())
            registry = discover(extra_dirs=[tmp])
            pipeline = Pipeline(registry)
            pipeline.set_target(
                pubkey_hex=pubkey_compressed(pubkey_point(PLANTED)).hex(),
                start=1, end=10 ** 12)
            pipeline.use_engine("static", candidates=candidates)
            pipeline.use_reporter("counting")
            return pipeline

    def test_pipeline_validates_and_reports_match(self):
        garbage = [0xDEADBEEF, PLANTED, 1]  # só PLANTED deriva o alvo
        pipeline = self._pipeline_with_user_plugin(garbage)
        result = pipeline.run()
        self.assertEqual(result["found"], [PLANTED])
        events = [e for e, _ in pipeline._reporters[0].events]
        self.assertIn("pipeline.start", events)
        self.assertIn("candidates.found", events)
        self.assertIn("match", events)
        self.assertIn("candidates.rejected", events)  # 2 inválidas rejeitadas
        self.assertIn("pipeline.summary", events)
        # O match reportado contém a prova (endereço derivado + WIF)
        match_payload = next(p for e, p in pipeline._reporters[0].events
                             if e == "match")
        self.assertEqual(match_payload["key_hex"], f"{PLANTED:064x}")
        self.assertTrue(match_payload["wif"].startswith("K"))

    def test_pipeline_stub_engine_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = discover()
            pipeline = Pipeline(registry)
            pipeline.set_target(
                pubkey_hex=pubkey_compressed(pubkey_point(PLANTED)).hex(),
                start=1, end=10 ** 11)
            pipeline.use_engine("stub", planted=PLANTED)
            events_path = os.path.join(tmp, "events.jsonl")
            pipeline.use_reporter("jsonl", path=events_path)
            result = pipeline.run()
            self.assertEqual(result["found"], [PLANTED])
            with open(events_path) as f:
                events = [json.loads(line)["event"] for line in f if line.strip()]
            self.assertIn("match", events)

    def test_jsonl_reporter_records_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            registry = discover()
            pipeline = Pipeline(registry)
            pipeline.set_target(
                pubkey_hex=pubkey_compressed(pubkey_point(PLANTED)).hex(),
                start=1, end=10 ** 11)
            pipeline.use_engine("stub", planted=PLANTED)
            events_path = os.path.join(tmp, "events.jsonl")
            pipeline.use_reporter("jsonl", path=events_path)
            pipeline.run()
            with open(events_path) as f:
                records = [json.loads(line) for line in f if line.strip()]
            summary = next(r for r in records if r["event"] == "pipeline.summary")
            self.assertEqual(summary["found_count"], 1)
            self.assertEqual(summary["candidates"], 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)

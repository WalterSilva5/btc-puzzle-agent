"""Engine: stub de teste — simula um motor dedicado sem GPU/binários."""

from puzzle.core import Engine


class StubEngine(Engine):
    name = "stub"
    description = ("motor simulado (tests/fake_worker.py) para provar o "
                   "encanamento — exige options.planted")

    def run(self, target_info, start, end, options, progress=None):
        from puzzle.adapters import run_stub

        planted = options.get("planted")
        if planted is None:
            raise ValueError("stub exige options['planted'] (hex ou int)")
        planted = int(planted, 16) if isinstance(planted, str) else planted
        result = run_stub(start, end, planted)
        return {
            "candidates": result["candidates"],
            "stats": {"returncode": result["returncode"],
                      "stdout": result["stdout"].strip()},
        }


def register(registry):
    registry.register_engine(StubEngine)

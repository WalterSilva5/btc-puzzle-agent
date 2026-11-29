"""Engine: motor CPU padrão (multiprocessing, P(k+1)=P(k)+G)."""

import json
import os

from puzzle.core import Engine


class PythonEngine(Engine):
    name = "python"
    description = ("motor CPU padrão — varredura incremental paralela, "
                   "com checkpoint retomável")

    def run(self, target_info, start, end, options, progress=None):
        from puzzle.search import scan_units
        from puzzle.workplan import new_checkpoint, save_checkpoint, split_range

        unit_size = options.get("unit_size", 1 << 20)
        workers = options.get("workers", os.cpu_count() or 4)
        checkpoint_path = options.get("checkpoint")
        units = split_range(start, end, unit_size)
        done = set()
        resumed = None

        if checkpoint_path and options.get("resume") and os.path.exists(checkpoint_path):
            with open(checkpoint_path) as f:
                checkpoint = json.load(f)
            if (checkpoint.get("range") == [start, end]
                    and checkpoint.get("unit_size") == unit_size):
                done = set(checkpoint.get("done", []))
                units = [u for u in units if u["index"] not in done]
                resumed = checkpoint.get("found")
            else:
                raise ValueError(
                    "checkpoint com range/unit_size diferentes — apague-o ou "
                    "use os mesmos parâmetros da execução original")
        if resumed:
            return {"candidates": [resumed], "stats": {"resumed": True,
                                                       "units_done": len(done)}}

        checkpoint = new_checkpoint(start, end, unit_size)
        checkpoint["done"] = sorted(done)

        def on_result(unit_start, unit_end, key, elapsed):
            index = (unit_start - start) // unit_size
            done.add(index)
            checkpoint["done"] = sorted(done)
            if checkpoint_path:
                save_checkpoint(checkpoint_path, checkpoint)
            if progress:
                progress({"unit_start": unit_start, "unit_end": unit_end,
                          "found": key, "elapsed": elapsed})

        found, stats = scan_units(units, target_info["target"], workers, on_result)
        if found is not None and checkpoint_path:
            checkpoint["found"] = found
            save_checkpoint(checkpoint_path, checkpoint)

        return {
            "candidates": [found] if found is not None else [],
            "stats": {**stats, "units_done": len(done), "workers": workers},
        }


def register(registry):
    registry.register_engine(PythonEngine)

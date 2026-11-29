"""Engine: keyhunt (albertobsd) — BSGS quando só há hash160 (sem pubkey)."""

from puzzle.core import Engine


class KeyhuntEngine(Engine):
    name = "keyhunt"
    description = ("keyhunt (BSGS) para alvos com apenas hash160 — "
                   "requer o binário keyhunt no PATH")

    def run(self, target_info, start, end, options, progress=None):
        from puzzle.adapters import run_keyhunt

        address = target_info.get("address")
        if not address:
            raise RuntimeError(
                "keyhunt precisa do endereço (arquivo de alvos) — informe "
                "o address na configuração")
        result = run_keyhunt(start, end, address,
                             threads=options.get("threads", 8),
                             mode=options.get("mode", "bsgs"),
                             timeout=options.get("timeout"))
        return {
            "candidates": result["candidates"],
            "stats": {"cmd": result["cmd"], "returncode": result["returncode"]},
        }


def register(registry):
    registry.register_engine(KeyhuntEngine)

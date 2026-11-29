"""Engine: Pollard's Kangaroo (pubkey exposta) — o caminho rápido dos puzzles."""

from puzzle.core import Engine


class KangarooEngine(Engine):
    name = "kangaroo"
    description = ("Pollard's Kangaroo (JeanLucPons) para pubkey exposta — "
                   "requer o binário Kangaroo no PATH")

    def run(self, target_info, start, end, options, progress=None):
        from puzzle.adapters import run_kangaroo

        pubkey_hex = target_info.get("pubkey_hex")
        if not pubkey_hex:
            raise RuntimeError(
                "kangaroo exige pubkey exposta — use um recon (blockstream/"
                "mempool) ou informe a pubkey na configuração")
        result = run_kangaroo(start, end, pubkey_hex,
                              threads=options.get("threads", 8),
                              timeout=options.get("timeout"))
        return {
            "candidates": result["candidates"],
            "stats": {"cmd": result["cmd"], "returncode": result["returncode"]},
        }


def register(registry):
    registry.register_engine(KangarooEngine)

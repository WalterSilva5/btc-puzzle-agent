"""Recon: reconhecimento on-chain via mempool.space (mesmo esquema Esplora)."""

from puzzle.core import Recon

BASE = "https://mempool.space/api"


class MempoolRecon(Recon):
    name = "mempool"
    description = ("dados públicos do endereço + pubkey exposta "
                   "(mempool.space — alternativa ao blockstream)")

    def resolve(self, address=None, pubkey_hex=None):
        import puzzle.onchain as onchain

        out = {"address": address, "pubkey_hex": pubkey_hex,
               "source": None, "format": None, "info": {}}
        if not address:
            return out
        try:
            info = onchain.address_info(address, base=BASE)
            chain = info["chain_stats"]
            out["info"] = {
                "tx_count": chain["tx_count"],
                "balance_sats": chain["funded_txo_sum"] - chain["spent_txo_sum"],
            }
            exposed = onchain.pubkeys_from_utxos(address, max_tx=3, base=BASE) or []
            if exposed and not out["pubkey_hex"]:
                out["pubkey_hex"] = exposed[0]["pubkey"]
                out["source"] = f"utxo:{exposed[0]['txid']}"
                out["format"] = exposed[0]["format"]
        except OSError as exc:
            out["info"]["error"] = f"falha de rede ({exc}) — seguindo sem recon"
        return out


def register(registry):
    registry.register_recon(MempoolRecon)

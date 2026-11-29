"""Consulta on-chain via explorador público (blockstream.info, sem chave de API).

Dados são públicos; a única meta é reconhecer o alvo do puzzle: endereço,
saldo, e a pubkey exposta no script de bloqueio (P2PK/P2TR) quando houver —
que muda a estratégia de busca (Kangaroo vs. keyhunt).
"""

import json
import urllib.error
import urllib.request

API = "https://blockstream.info/api"
_TIMEOUT = 20
_UA = {"User-Agent": "btc-puzzle-agent/0.1"}


def _get(path, base=API):
    req = urllib.request.Request(base + path, headers=_UA)
    with urllib.request.urlopen(req, timeout=_TIMEOUT) as resp:
        return json.loads(resp.read().decode())


def address_info(addr, base=API):
    return _get(f"/address/{addr}", base)


def utxos(addr, base=API):
    """Lista de UTXOs. Retorna None se o endereço tiver UTXOs demais
    (a API da Esplora responde 400 acima do limite dela)."""
    try:
        return _get(f"/address/{addr}/utxo", base)
    except urllib.error.HTTPError as e:
        if e.code == 400:
            return None  # endereço com UTXOs demais para o endpoint
        raise


def tx(txid, base=API):
    return _get(f"/tx/{txid}", base)


def parse_pubkey_script(script_hex: str):
    """Extrai pubkey de scripts P2PK (33/65 bytes) e P2TR (x-only).

    Retorna dict {format, pubkey[, note]} ou None para outros formatos.
    """
    b = bytes.fromhex(script_hex)
    if not b:
        return None
    # P2PK: OP_PUSHLEN <pubkey> OP_CHECKSIG
    if len(b) == b[0] + 2 and b[0] in (0x21, 0x41) and b[-1] == 0xAC:
        return {"format": "p2pk", "pubkey": b[1:-1].hex()}
    # P2TR: OP_1 <32 bytes x-only> OP_CHECKSIG
    if len(b) == 35 and b[0] == 0x51 and b[1] == 0x20 and b[34] == 0xAC:
        return {
            "format": "p2tr-x-only",
            "pubkey": "02" + b[2:34].hex(),
            "note": "x-only: paridade de Y desconhecida (varredura cobre ambas)",
        }
    return None


def pubkeys_from_utxos(addr, max_tx=3, base=API):
    """Procura pubkeys expostas nos UTXOs do endereço (até max_tx consultas)."""
    listing = utxos(addr, base)
    if listing is None:
        return None  # indica 'não foi possível listar UTXOs'
    out = []
    for u in listing[:max_tx]:
        t = tx(u["txid"], base)
        vo = t["vout"][u["vout"]]
        parsed = parse_pubkey_script(vo["scriptpubkey"])
        if parsed:
            parsed["value_sats"] = u["value"]
            parsed["txid"] = u["txid"]
            out.append(parsed)
    return out

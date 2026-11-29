"""Varredura de intervalos de chaves privadas (motor Python).

Cada worker percorre seu subintervalo usando P(k+1) = P(k) + G — uma única
inversão modular por chave (~10^5 chaves/s por núcleo). Suficiente para
ranges pequenos, testes e validação do framework. Para ranges reais de
puzzle (>2^60) use os adaptadores de GPU/C descritos no README; este motor
existe para provar correção ponta a ponta.

Modos de alvo:
- pubkey exposta: compara o X do ponto (rápido, sem hash).
- apenas endereço: calcula hash160 de cada pubkey candidata e compara.
"""

import time
from multiprocessing import Pool

from .secp256k1 import P, G, scalar_mult, pubkey_compressed
from .address import hash160

GX, GY = G


class Target:
    """Alvo de busca: pubkey exposta e/ou hash160 conhecidos."""

    def __init__(self, pubkey=None, hash160s=()):
        self.pubkey_point = tuple(pubkey) if pubkey else None
        self.pubkey_x = pubkey[0] if pubkey else None
        self.hash160s = {h if isinstance(h, bytes) else bytes.fromhex(h) for h in hash160s}

    @classmethod
    def from_pubkey_hex(cls, hexstr: str):
        """A partir de pubkey em hex: comprimida (33, 02/03) ou não (65, 04)."""
        raw = bytes.fromhex(hexstr)
        if len(raw) == 33 and raw[0] in (2, 3):
            x = int.from_bytes(raw[1:], "big")
            y_sq = (pow(x, 3, P) + 7) % P
            y = pow(y_sq, (P + 1) // 4, P)
            if (y * y) % P != y_sq:
                raise ValueError("X informado não está na curva secp256k1")
            if (y & 1) != (raw[0] & 1):
                y = P - y  # ajusta o y ao prefixo informado
            return cls(pubkey=(x, y))
        if len(raw) == 65 and raw[0] == 4:
            x = int.from_bytes(raw[1:33], "big")
            y = int.from_bytes(raw[33:], "big")
        else:
            raise ValueError("esperada pubkey em hex (33 bytes 02/03 ou 65 bytes 04)")
        if (y * y - pow(x, 3, P) - 7) % P != 0:
            raise ValueError("ponto não está na curva secp256k1")
        return cls(pubkey=(x, y))

    @classmethod
    def from_pubkey_point(cls, point):
        return cls(pubkey=point)

    @classmethod
    def from_hash160_hex(cls, hexstr: str):
        return cls(hash160s=[hexstr])

    def matches(self, k: int, point) -> bool:
        if self.pubkey_x is not None and point[0] == self.pubkey_x:
            return True
        if self.hash160s and hash160(pubkey_compressed(point)) in self.hash160s:
            return True
        return False


def _scan_unit(args):
    """Varre [start, end] procurando uma chave que bata no alvo.

    Retorna (start, found_key | None, elapsed).
    """
    start, end, target = args
    began = time.monotonic()

    x, y = scalar_mult(start)  # P(start) = start * G

    for k in range(start, end + 1):
        if target.matches(k, (x, y)):
            return start, k, time.monotonic() - began

        # P(k+1) = P(k) + G — soma afim inline para o loop quente.
        if x == GX and y == GY:
            # P(k) == G → P(k+1) = 2G (dobra; só acontece para k=1).
            lam = (3 * x * x) * pow(2 * y, -1, P) % P
            x3 = (lam * lam - 2 * x) % P
            y3 = (lam * (x - x3) - y) % P
        else:
            lam = (y - GY) * pow((x - GX) % P, -1, P) % P
            x3 = (lam * lam - x - GX) % P
            y3 = (lam * (x - x3) - y) % P
        x, y = x3, y3

    return start, None, time.monotonic() - began


def scan_units(units, target, workers, on_result=None):
    """Executa unidades de trabalho em paralelo.

    Para no primeiro match (encerra o pool) ou após completar tudo.
    Retorna (found_key | None, stats).
    """
    stats = {"units_done": 0, "keys_scanned": 0, "elapsed": 0.0}
    found_key = None
    args = [(u["start"], u["end"], target) for u in units]

    with Pool(workers) as pool:
        for unit_start, key, elapsed in pool.imap_unordered(_scan_unit, args):
            unit = next(u for u in units if u["start"] == unit_start)
            n_keys = unit["end"] - unit["start"] + 1
            stats["units_done"] += 1
            stats["keys_scanned"] += n_keys
            stats["elapsed"] += elapsed
            if on_result:
                on_result(unit_start, unit["end"], key, elapsed)
            if key is not None:
                found_key = key
                break

    return found_key, stats

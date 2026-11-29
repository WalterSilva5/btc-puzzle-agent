"""Derivação de endereços Bitcoin a partir de chaves/pontos.

Suporta P2PKH (base58check, 1...) e P2WPKH (bech32, bc1q...), que cobrem
os formatos usados pelos puzzles conhecidos.
"""

import hashlib

from .secp256k1 import pubkey_point, pubkey_compressed


# ---------------------------------------------------------------------------
# Hashes
# ---------------------------------------------------------------------------

def _ripemd(data: bytes) -> bytes:
    try:
        h = hashlib.new("ripemd160")
        h.update(data)
        return h.digest()
    except (ValueError, TypeError):
        from .ripemd160 import ripemd160 as _py_ripemd160
        return _py_ripemd160(data)


def hash160(data: bytes) -> bytes:
    """SHA-256 seguido de RIPEMD-160."""
    return _ripemd(hashlib.sha256(data).digest())


# ---------------------------------------------------------------------------
# Base58Check (P2PKH / WIF)
# ---------------------------------------------------------------------------

B58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def base58check(version: bytes, payload: bytes) -> str:
    data = version + payload
    checksum = hashlib.sha256(hashlib.sha256(data).digest()).digest()[:4]
    full = data + checksum
    num = int.from_bytes(full, "big")
    encoded = ""
    while num:
        num, rem = divmod(num, 58)
        encoded = B58_ALPHABET[rem] + encoded
    for byte in full:
        if byte == 0:
            encoded = "1" + encoded
        else:
            break
    return encoded


def p2pkh_address(pubkey: bytes) -> str:
    """Endereço legacy P2PKH a partir da pubkey serializada."""
    return base58check(b"\x00", hash160(pubkey))


def wif_from_privkey(k: int, compressed: bool = True) -> str:
    """WIF (rede mainnet). Usa o sufixo 0x01 quando a pubkey é comprimida."""
    payload = k.to_bytes(32, "big")
    if compressed:
        payload += b"\x01"
    return base58check(b"\x80", payload)


# ---------------------------------------------------------------------------
# Bech32 (P2WPKH) — conforme BIP 173
# ---------------------------------------------------------------------------

BECH32_CHARSET = "qpzry9x8gf2tvdw0s3jn54khce6mua7l"


def _bech32_polymod(values):
    gen = [0x3B6A57B2, 0x26508E6D, 0x1EA119FA, 0x3D4233DD, 0x2A1462B3]
    chk = 1
    for value in values:
        top = chk >> 25
        chk = (chk & 0x1FFFFFF) << 5 ^ value
        for i in range(5):
            chk ^= gen[i] if ((top >> i) & 1) else 0
    return chk


def _bech32_hrp_expand(hrp):
    return [ord(c) >> 5 for c in hrp] + [0] + [ord(c) & 31 for c in hrp]


def _bech32_create_checksum(hrp, data):
    values = _bech32_hrp_expand(hrp) + data
    polymod = _bech32_polymod(values + [0, 0, 0, 0, 0, 0]) ^ 1
    return [(polymod >> 5 * (5 - i)) & 31 for i in range(6)]


def bech32_encode(hrp, data):
    combined = data + _bech32_create_checksum(hrp, data)
    return hrp + "1" + "".join(BECH32_CHARSET[d] for d in combined)


def _convertbits(data, frombits, tobits, pad=True):
    acc = 0
    bits = 0
    ret = []
    maxv = (1 << tobits) - 1
    for value in data:
        acc = (acc << frombits) | value
        bits += frombits
        while bits >= tobits:
            bits -= tobits
            ret.append((acc >> bits) & maxv)
    if pad and bits:
        ret.append((acc << (tobits - bits)) & maxv)
    return ret


def p2wpkh_address(pubkey: bytes, hrp: str = "bc") -> str:
    """Endereço segwit nativo P2WPKH a partir da pubkey comprimida."""
    witness_program = hash160(pubkey)
    return bech32_encode(hrp, [0] + _convertbits(witness_program, 8, 5))


def addresses_from_pubkey(pubkey: bytes):
    """Todas as variantes de endereço relevantes para a pubkey."""
    return {
        "p2pkh": p2pkh_address(pubkey),
        "p2wpkh": p2wpkh_address(pubkey),
    }


def addresses_from_privkey(k: int):
    """Endereços (P2PKH e P2WPKH) + WIF para uma chave privada."""
    pubkey = pubkey_compressed(pubkey_point(k))
    out = addresses_from_pubkey(pubkey)
    out["wif"] = wif_from_privkey(k)
    return out


# ---------------------------------------------------------------------------
# Decodificação de endereços (para buscar hash160 a partir do alvo)
# ---------------------------------------------------------------------------

def decode_base58_address(addr: str) -> bytes:
    """Decodifica endereço P2PKH/P2SH validando checksum. Retorna hash160."""
    if not addr or any(c not in B58_ALPHABET for c in addr):
        raise ValueError(f"endereço base58 inválido: {addr!r}")
    num = 0
    for c in addr:
        num = num * 58 + B58_ALPHABET.index(c)
    raw = num.to_bytes(25, "big")
    if base58check(raw[:1], raw[1:-4]) != addr:
        raise ValueError("checksum do endereço inválido")
    return raw[1:-4]


def bech32_decode(addr: str):
    """Decodifica endereço bech32 P2WPKH v0. Retorna (hrp, hash160)."""
    addr = addr.lower()
    pos = addr.rfind("1")
    if pos < 1:
        raise ValueError(f"endereço bech32 inválido: {addr!r}")
    hrp, data_part = addr[:pos], addr[pos + 1:]
    data = [BECH32_CHARSET.index(c) for c in data_part]
    if _bech32_polymod(_bech32_hrp_expand(hrp) + data) != 1:
        raise ValueError("checksum bech32 inválido")
    values = data[:-6]
    if values[0] != 0:
        raise ValueError("só witness version 0 (P2WPKH) é suportado")
    program = _convertbits(values[1:], 5, 8, pad=False)
    if len(program) != 20:
        raise ValueError("esperado P2WPKH (programa de 20 bytes)")
    return hrp, bytes(program)


def hash160_from_address(addr: str) -> bytes:
    """hash160 alvo a partir de endereço P2PKH (1...) ou P2WPKH (bc1q...)."""
    if addr.lower().startswith(("bc1q", "bc1p", "tb1q")):
        return bech32_decode(addr)[1]
    return decode_base58_address(addr)

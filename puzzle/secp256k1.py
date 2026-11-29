"""secp256k1 em Python puro — derivação de pubkey e escaneamento incremental.

Duas rotinas:
- scalar_mult: multiplicação escalar completa (para validação pontual, lenta).
- O loop incremental do scanner (search.py) usa P(k+1) = P(k) + G: uma única
  inversão modular por chave, que é o gargalo dominante.

Constantes do padrão SEC 2 v2 (secp256k1).
"""

P = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEFFFFFC2F
N = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
GX = 0x79BE667EF9DCBBAC55A06295CE870B07029BFCDB2DCE28D959F2815B16F81798
GY = 0x483ADA7726A3C4655DA4FBFC0E1108A8FD17B448A68554199C47D08FFB10D4B8
G = (GX, GY)


def point_add(p, q):
    """Soma de pontos afins. None representa o ponto no infinito."""
    if p is None:
        return q
    if q is None:
        return p
    x1, y1 = p
    x2, y2 = q
    if x1 == x2:
        if (y1 + y2) % P == 0:
            return None
        lam = (3 * x1 * x1) * pow(2 * y1, -1, P) % P
    else:
        lam = (y2 - y1) * pow(x2 - x1, -1, P) % P
    x3 = (lam * lam - x1 - x2) % P
    y3 = (lam * (x1 - x3) - y1) % P
    return (x3, y3)


def scalar_mult(k, point=G):
    """k * point por double-and-add (afim). ~1ms por chamada."""
    if not 0 <= k < N:
        raise ValueError("escalar fora de [0, N-1]")
    result = None
    addend = point
    while k:
        if k & 1:
            result = point_add(result, addend)
        addend = point_add(addend, addend)
        k >>= 1
    return result


def pubkey_point(k):
    """Ponto da pubkey para a chave privada k (1 <= k < N)."""
    if not 1 <= k < N:
        raise ValueError("chave privada fora do intervalo [1, N-1]")
    return scalar_mult(k)


def pubkey_compressed(point):
    """Serialização comprimida (33 bytes): 02/03 + X."""
    x, y = point
    prefix = b"\x03" if y & 1 else b"\x02"
    return prefix + x.to_bytes(32, "big")

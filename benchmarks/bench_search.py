"""Benchmark do motor Python: chaves/s agregado com 24 workers."""

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from puzzle.search import Target, scan_units
from puzzle.workplan import split_range
from puzzle.secp256k1 import pubkey_compressed, pubkey_point


def main():
    start = 1 << 60
    n = 24_000_000
    # chave no FIM do range: força varredura completa (medição honesta)
    expected = start + n - 1
    target = Target.from_pubkey_hex(pubkey_compressed(pubkey_point(expected)).hex())
    began = time.monotonic()
    found, stats = scan_units(
        split_range(start, start + n - 1, 1_000_000), target, workers=24)
    elapsed = time.monotonic() - began
    print(f"encontrada: {'0x%x' % found if found else None} "
          f"(esperada 0x{expected:x})")
    print(f"{stats['keys_scanned']:,} chaves em {elapsed:.1f}s "
          f"({stats['keys_scanned'] / elapsed:,.0f} chaves/s agregado, 24 workers)")


if __name__ == "__main__":
    main()

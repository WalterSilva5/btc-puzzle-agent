"""Worker de teste: simula um motor dedicado que 'encontra' a chave plantada.

Serve para provar o encanamento dos adaptadores (execução via subprocess,
extração de candidatas, validação) sem precisar de GPU/binários reais.
"""

import argparse
import time


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--planted", type=int, required=True)
    ap.add_argument("--delay", type=float, default=0.3)
    args = ap.parse_args()

    time.sleep(args.delay)  # simula trabalho do motor
    if args.start <= args.planted <= args.end:
        print(f"Key found: 0x{args.planted:064x}")
    else:
        print(f"no key in range [{args.start:x}, {args.end:x}]")


if __name__ == "__main__":
    main()

"""Reporter: imprime os eventos do pipeline no terminal."""

import sys

from puzzle.core import Reporter


class ConsoleReporter(Reporter):
    name = "console"
    description = "imprime eventos formatados no terminal"

    def report(self, event, payload):
        if event == "pipeline.start":
            print(f"[pipeline] alvo {payload.get('address') or payload.get('pubkey_hex')} "
                  f"| range {payload['range'][0]}..{payload['range'][1]} "
                  f"| engine {payload['engine']}")
        elif event == "recon.pubkey_found":
            print(f"[recon] pubkey exposta ({payload.get('format')}, "
                  f"{payload.get('source')}): {payload['pubkey_hex']}")
        elif event == "engine.progress":
            found = payload.get("found")
            if found is None:
                print(f"  unidade {payload['unit_start']}..{payload['unit_end']} "
                      f"limpa em {payload['elapsed']:.1f}s")
            else:
                print(f"  unidade {payload['unit_start']}..{payload['unit_end']}: "
                      f"candidata {found:x}")
        elif event == "candidates.found":
            print(f"[engine] candidatas retornadas: {payload['count']}")
        elif event == "candidates.rejected":
            print(f"[validação] {payload['count']} candidata(s) rejeitada(s) "
                  f"(não derivam o endereço alvo)")
        elif event == "match":
            print("=" * 60)
            print(f"MATCH VALIDADO: {payload['key_hex']}")
            print(f"  WIF:    {payload['wif']}")
            print(f"  P2PKH:  {payload['p2pkh']}")
            print(f"  P2WPKH: {payload['p2wpkh']}")
            print("=" * 60)
        elif event == "pipeline.summary":
            stats = payload.get("stats", {})
            print(f"[fim] engine={payload['engine']} "
                  f"candidatas={payload['candidates']} "
                  f"validadas={payload['found_count']}")


def register(registry):
    registry.register_reporter(ConsoleReporter)

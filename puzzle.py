#!/usr/bin/env python3
"""CLI do puzzle agent.

Subcomandos:
  address   — deriva endereços (P2PKH/P2WPKH) e WIF de uma chave privada.
  validate  — verifica se uma chave candidata bate no endereço/pubkey alvo.
  split     — mostra as unidades de trabalho de um intervalo.
  search    — varre o intervalo em paralelo, com checkpoint retomável.
  demo      — gera um mini-puzzle aleatório e resolve, provando o pipeline.

Só a biblioteca padrão é usada. Para ranges reais, veja README (adaptadores).
"""

import argparse
import json
import os
import random
import subprocess
import sys
import time

from puzzle.address import addresses_from_privkey, hash160_from_address
from puzzle.secp256k1 import pubkey_point, pubkey_compressed
from puzzle.search import Target, scan_units
from puzzle.workplan import split_range, new_checkpoint, save_checkpoint


def _target_from_args(target_addr: str, pubkey_hex: str) -> Target:
    if pubkey_hex:
        t = Target.from_pubkey_hex(pubkey_hex)
        if target_addr:
            # Confere se a pubkey derivada bate com o endereço informado.
            from puzzle.address import addresses_from_pubkey
            derived = addresses_from_pubkey(pubkey_compressed(t.pubkey_point))
            if target_addr not in derived.values():
                print(f"[!] endereço {target_addr} não corresponde à pubkey informada "
                      f"(derivadas: {', '.join(derived.values())})", file=sys.stderr)
                sys.exit(2)
        return t
    if not target_addr:
        print("[!] informe --target ou --pubkey", file=sys.stderr)
        sys.exit(2)
    from puzzle.address import hash160_from_address
    return Target(hash160s=[hash160_from_address(target_addr)])


def cmd_address(args):
    k = int(args.key, 16) if args.key.startswith("0x") else int(args.key, 16)
    info = addresses_from_privkey(k)
    print(f"chave privada (hex): {k:064x}")
    print(f"chave privada (WIF): {info['wif']}")
    print(f"pubkey comprimida:   {pubkey_compressed(pubkey_point(k)).hex()}")
    print(f"endereço P2PKH:      {info['p2pkh']}")
    print(f"endereço P2WPKH:     {info['p2wpkh']}")


def cmd_validate(args):
    target = _target_from_args(args.target, args.pubkey)
    k = int(args.key, 16)
    point = pubkey_point(k)
    if target.matches(k, point):
        info = addresses_from_privkey(k)
        print(f"MATCH — chave {k:064x}")
        print(f"  WIF:        {info['wif']}")
        print(f"  P2PKH:      {info['p2pkh']}")
        print(f"  P2WPKH:     {info['p2wpkh']}")
        return 0
    print(f"NO MATCH — {k:064x} não corresponde ao alvo.")
    return 1


def cmd_split(args):
    units = split_range(args.start, args.end, args.unit_size)
    print(f"{len(units)} unidades de {args.unit_size} chaves "
          f"({args.start}..{args.end})")
    for u in units[: args.limit]:
        print(f"  #{u['index']}: {u['start']} .. {u['end']}")
    if len(units) > args.limit:
        print(f"  ... ({len(units) - args.limit} omitidas)")


def cmd_search(args):
    target = _target_from_args(args.target, args.pubkey)
    units = split_range(args.start, args.end, args.unit_size)
    checkpoint = new_checkpoint(args.start, args.end, args.unit_size)
    checkpoint_path = args.checkpoint

    if args.resume and os.path.exists(checkpoint_path):
        with open(checkpoint_path) as f:
            checkpoint = json.load(f)
        if checkpoint["range"] != [args.start, args.end] or \
                checkpoint["unit_size"] != args.unit_size:
            print("[!] checkpoint com range/unit_size diferente — abortando.",
                  file=sys.stderr)
            sys.exit(2)
        done = set(checkpoint["done"])
        units = [u for u in units if u["index"] not in done]
        print(f"[resume] {len(checkpoint['done'])} unidades já concluídas, "
              f"{len(units)} restantes.")
        if checkpoint.get("found"):
            _report_found(checkpoint["found"])
            return 0

    total = len(units)
    began = time.monotonic()
    completed = set()

    def on_result(unit_start, unit_end, key, elapsed):
        unit_index = (unit_start - args.start) // args.unit_size
        completed.add(unit_index)
        checkpoint["done"] = sorted(completed)
        if key is None:
            print(f"  unidade {unit_index} ({unit_start}..{unit_end}) "
                  f"limpa em {elapsed:.1f}s")
        save_checkpoint(checkpoint_path, checkpoint)

    found, stats = scan_units(units, target, args.workers, on_result)
    if found is not None:
        checkpoint["found"] = found
        save_checkpoint(checkpoint_path, checkpoint)
        _report_found(found)
        return 0

    print(f"[ok] nenhuma chave no intervalo. "
          f"{stats['keys_scanned']:,} chaves em "
          f"{time.monotonic() - began:.1f}s "
          f"({stats['keys_scanned'] / max(time.monotonic() - began, 1e-9):,.0f} chaves/s)")
    return 1


def _report_found(k: int):
    info = addresses_from_privkey(k)
    print("=" * 60)
    print(f"CHAVE ENCONTRADA: {k:064x}")
    print(f"  WIF:    {info['wif']}")
    print(f"  P2PKH:  {info['p2pkh']}")
    print(f"  P2WPKH: {info['p2wpkh']}")
    print("=" * 60)


def cmd_onchain(args):
    """Dados públicos do endereço + detecção de pubkey exposta nos UTXOs."""
    import puzzle.onchain as onchain
    try:
        info = onchain.address_info(args.target)
        ut = onchain.utxos(args.target)
        found = onchain.pubkeys_from_utxos(args.target, max_tx=args.max_tx)
    except OSError as e:
        print(f"[!] falha de rede ao consultar o explorador: {e}", file=sys.stderr)
        return 2

    chain = info["chain_stats"]
    mem = info["mempool_stats"]
    sats = chain["funded_txo_sum"] - chain["spent_txo_sum"]
    print(f"endereço:      {args.target}")
    print(f"transações:    {chain['tx_count']} (mempool: {mem['tx_count']})")
    print(f"saldo aprox.:  {sats:,} sats")
    if ut is None:
        print(f"utxos:         lista indisponível (endereço com UTXOs demais "
              f"para o endpoint público)")
    else:
        print(f"utxos:         {len(ut)} (examinando até {args.max_tx} por pubkey)")
    for p in found or []:
        note = f" [{p['note']}]" if p.get("note") else ""
        print(f"pubkey exposta ({p['format']}){note}: {p['pubkey']}")
        print(f"  em {p['txid']} ({p['value_sats']:,} sats)")
    if found:
        print(f"→ estratégia: pubkey exposta ⇒ kangaroo:\n"
              f"  puzzle.py run-adapter --tool kangaroo --pubkey {found[0]['pubkey']} "
              f"--start <N> --end <N>")
    else:
        print("→ nenhuma pubkey exposta detectada (ou UTXOs demais para listar). "
              "Se a pubkey for conhecida, informe com --pubkey; senão a busca é "
              "por hash160 (keyhunt/BSGS).")
    return 0


def cmd_plugins(args):
    """Lista as extensões disponíveis (builtin + drop-in do usuário)."""
    from puzzle.plugin_loader import discover
    registry = discover()
    listing = registry.listing()
    icons = {"engine": "⚙", "recon": "🔎", "reporter": "📡"}
    for kind, items in listing.items():
        print(f"{icons[kind]} {kind}:")
        if not items:
            print("  (nenhuma)")
        for name, meta in sorted(items.items()):
            print(f"  {name:14} {meta['description']}")
    return 0


def cmd_run(args):
    """Executa o pipeline completo a partir de um arquivo de configuração.

    Componível: recon + engine + reporters definidos no JSON (ver
    agent.example.json e docs/EXTENSIONS.md).
    """
    from puzzle.core import Pipeline
    from puzzle.plugin_loader import discover

    with open(args.config) as f:
        cfg = json.load(f)

    target_cfg = cfg.get("target", {})
    range_cfg = target_cfg.get("range", {})
    if not range_cfg:
        print("[!] configuração sem target.range", file=sys.stderr)
        return 2

    pipeline = Pipeline(discover())
    pipeline.set_target(
        address=target_cfg.get("address"),
        pubkey_hex=target_cfg.get("pubkey"),
        start=int(str(range_cfg["start"]), 0),
        end=int(str(range_cfg["end"]), 0),
    )
    if cfg.get("recon"):
        pipeline.use_recon(cfg["recon"]["name"], **cfg["recon"].get("options", {}))
    pipeline.use_engine(cfg["engine"]["name"], **cfg["engine"].get("options", {}))
    for reporter_cfg in cfg.get("reporters", []):
        pipeline.use_reporter(reporter_cfg["name"],
                              **reporter_cfg.get("options", {}))

    result = pipeline.run()
    # O ConsoleReporter já imprimiu os matches; aqui só o código de saída.
    if not result["found"]:
        print("[run] nenhuma chave validada no range.")
        return 1
    return 0


def cmd_run_adapter(args):
    """Executa um motor dedicado e valida as candidatas contra o alvo.

    Reescrito sobre o Pipeline: o fluxo é idêntico ao `run` configurado
    (engine + validação inegociável + reporters).
    """
    from puzzle.core import Pipeline
    from puzzle.plugin_loader import discover

    engine_name = {"demo": "stub"}.get(args.tool, args.tool)
    if engine_name == "stub" and not args.planted:
        print("[!] --planted é obrigatório no modo demo", file=sys.stderr)
        return 2
    if engine_name == "kangaroo" and not args.pubkey:
        print("[!] kangaroo exige --pubkey", file=sys.stderr)
        return 2
    if engine_name == "keyhunt" and not args.target:
        print("[!] keyhunt exige --target", file=sys.stderr)
        return 2

    options = {"threads": args.threads}
    if args.planted:
        options["planted"] = args.planted

    pipeline = Pipeline(discover())
    pipeline.set_target(address=args.target, pubkey_hex=args.pubkey,
                        start=args.start, end=args.end)
    pipeline.use_engine(engine_name, **options)
    pipeline.use_reporter("console")
    result = pipeline.run()
    return 0 if result["found"] else 1


def cmd_demo(args):
    """Gera um mini-puzzle e resolve, provando o pipeline ponta a ponta."""
    top = args.top or 200_000
    secret = random.randint(top // 2, top - 1)
    addresses = addresses_from_privkey(secret)
    print(f"[demo] chave secreta sorteada no range [1, {top:,}] "
          f"(não mostrada até o fim).")
    print(f"[demo] alvo: P2PKH {addresses['p2pkh']}")

    target = _target_from_args(addresses["p2pkh"], None)
    began = time.monotonic()
    found, _ = scan_units(split_range(1, top, 1000), target, args.workers)
    elapsed = time.monotonic() - began

    if found == secret:
        print(f"[demo] SUCESSO: chave {found:064x} encontrada em {elapsed:.1f}s "
              f"e confere com o alvo.")
        return 0
    print(f"[demo] FALHA: esperada {secret:064x}, obtida {found}.")
    return 1


def main():
    ap = argparse.ArgumentParser(prog="puzzle.py",
                                 description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("address", help="deriva endereços de uma chave privada")
    p.add_argument("--key", required=True, help="chave privada em hex")
    p.set_defaults(func=cmd_address)

    p = sub.add_parser("validate", help="valida chave candidata contra o alvo")
    p.add_argument("--key", required=True, help="chave candidata em hex")
    p.add_argument("--target", help="endereço alvo (P2PKH ou P2WPKH)")
    p.add_argument("--pubkey", help="pubkey comprimida em hex (alternativa)")
    p.set_defaults(func=cmd_validate)

    p = sub.add_parser("split", help="mostra a divisão do intervalo")
    p.add_argument("--start", type=lambda s: int(s, 0), required=True)
    p.add_argument("--end", type=lambda s: int(s, 0), required=True)
    p.add_argument("--unit-size", type=lambda s: int(s, 0), default=1 << 20)
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("search", help="varre o intervalo em paralelo")
    p.add_argument("--start", type=lambda s: int(s, 0), required=True)
    p.add_argument("--end", type=lambda s: int(s, 0), required=True)
    p.add_argument("--target", help="endereço alvo (P2PKH ou P2WPKH)")
    p.add_argument("--pubkey", help="pubkey comprimida em hex (mais rápido)")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    p.add_argument("--unit-size", type=lambda s: int(s, 0), default=1 << 20)
    p.add_argument("--checkpoint", default="progress.json")
    p.add_argument("--resume", action="store_true")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("demo", help="mini-puzzle auto-contido (prova do pipeline)")
    p.add_argument("--workers", type=int, default=os.cpu_count() or 4)
    p.add_argument("--top", type=int, default=200_000)
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("onchain",
                       help="dados públicos do endereço + pubkey exposta (explorador)")
    p.add_argument("--target", required=True, help="endereço alvo do puzzle")
    p.add_argument("--max-tx", type=int, default=3,
                   help="máx. de UTXOs a examinar pela pubkey (padrão: 3)")
    p.set_defaults(func=cmd_onchain)

    p = sub.add_parser("run-adapter",
                       help="executa motor dedicado (kangaroo/keyhunt/demo) e valida")
    p.add_argument("--tool", choices=["demo", "kangaroo", "keyhunt"], required=True)
    p.add_argument("--start", type=lambda s: int(s, 0), required=True)
    p.add_argument("--end", type=lambda s: int(s, 0), required=True)
    p.add_argument("--target", help="endereço alvo (exigido por keyhunt)")
    p.add_argument("--pubkey", help="pubkey em hex (exigida por kangaroo)")
    p.add_argument("--planted", help="só no modo demo: chave plantada em hex")
    p.add_argument("--threads", type=int, default=8)
    p.set_defaults(func=cmd_run_adapter)

    p = sub.add_parser("plugins", help="lista extensões disponíveis (engines/recons/reporters)")
    p.set_defaults(func=cmd_plugins)

    p = sub.add_parser("run", help="executa pipeline a partir de agent.json (componível)")
    p.add_argument("--config", default="agent.json",
                   help="arquivo de configuração (ver agent.example.json)")
    p.set_defaults(func=cmd_run)

    args = ap.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()

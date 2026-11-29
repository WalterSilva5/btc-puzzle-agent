# btc-puzzle-agent

Orquestrador para resolver desafios públicos de chave privada Bitcoin
("puzzle transactions") — desafios que **divulgam o intervalo de chaves e o
endereço** para quem encontrar a chave. O agente divide o intervalo, varre
em paralelo com checkpoint retomável e valida toda chave candidata contra o
endereço antes de reportar.

> **Escopo**: só para desafios públicos (funds oferecidos a quem achar a
> chave) ou carteiras próprias. O framework não "quebra" criptografia — a
> viabilidade vem do intervalo reduzido do puzzle e do tempo de máquina.

## Arquitetura

```
puzzle.py            CLI (address | validate | split | search | onchain | run-adapter | demo)
puzzle/
  secp256k1.py       curva (soma afim, double-and-add, serialização)
  ripemd160.py       RIPEMD-160 puro (fallback quando OpenSSL não expõe)
  address.py         hash160, base58check, bech32, WIF, decodificação de endereços
  workplan.py        divisão determinística do range + checkpoint atômico
  search.py          motor de varredura (multiprocessing, P(k+1)=P(k)+G)
  onchain.py         consulta ao explorador público + parsing de scripts P2PK/P2TR
  adapters.py        orquestração de motores dedicados (Kangaroo/keyhunt) + stub
tests/
  test_pipeline.py   vetores RIPEMD-160/secp256k1/BIP173 + stub end-to-end
  fake_worker.py     motor simulado para testar adaptadores sem GPU
```

## Uso

```bash
# provas do pipeline (vetores + busca com chave plantada + stub de adaptador)
python3 -m unittest tests.test_pipeline -v

# prova ponta a ponta: sorteia um mini-puzzle e resolve
python3 puzzle.py demo

# derivação de endereços
python3 puzzle.py address --key 0x1

# validação de uma chave candidata
python3 puzzle.py validate --key <hex> --target <endereço-alvo>
python3 puzzle.py validate --key <hex> --pubkey <pubkey-hex>

# varredura com checkpoint (retomável com --resume)
python3 puzzle.py search --start 0x8000000000000000 --end 0xffffffffffffffff \
    --target <endereço> --workers 24 --unit-size 1048576 --checkpoint progress.json
python3 puzzle.py search --start ... --end ... --target ... --resume

# dados públicos do endereço + detecção de pubkey exposta (blockstream.info)
python3 puzzle.py onchain --target <endereço>

# executa motor dedicado e valida as candidatas contra o alvo
python3 puzzle.py run-adapter --tool kangaroo --pubkey <hex> --start <N> --end <N>
python3 puzzle.py run-adapter --tool keyhunt --target <endereço> --start <N> --end <N>
python3 puzzle.py run-adapter --tool demo --planted <hex> --pubkey <hex> \
    --start 1 --end 100000000000   # stub de teste (sem GPU)
```

## Limites honestos do motor Python

- Medido nesta máquina (24 núcleos): **~30k chaves/s por núcleo**
  (~700k chaves/s agregado). Bom para ranges pequenos, testes e validação
  do framework — a varredura completa de um puzzle real é inviável aqui.
- `stats["keys_scanned"]` é um **limite inferior** quando a busca termina
  antecipada (unidades em voo são descartadas no `break`).
- Ranges reais exigem os motores dedicados abaixo; o framework continua
  útil como validador e orquestrador:

| Ferramenta | Quando usar |
|---|---|
| [JeanLucPons/Kangaroo](https://github.com/JeanLucPons/Kangaroo) | **pubkey exposta** (Pollard's Kangaroo, ECDLP — ordens de grandeza mais rápido) |
| [keyhunt](https://github.com/albertobsd/keyhunt) | só hash160 disponível (BSGS) |
| [Bitcrack](https://github.com/brichacek/iceland/)(forks) | varredura contígua em GPU |

Fluxo recomendado com GPU: rode a ferramenta no range → pegue a chave
candidata → **valide aqui** com `puzzle.py validate` antes de considerar
resolvido (a ferramenta certa nunca erra, mas o transcritor manual sim).

## Segurança

- A chave encontrada é sigilosa até você decidir o que fazer com ela
  (o CLI só imprime no seu terminal).
- Nenhuma transação é criada ou enviada pelo framework.
- Checkpoint e logs ficam em disco local; não poste a chave em nenhum lugar
  sem decidir antes (fundos em puzzle virados ficam vulneráveis a snipers).

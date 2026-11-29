# btc-puzzle-agent

Framework colaborativo e **extensível** para resolver desafios públicos de
chave privada Bitcoin ("puzzle transactions") — desafios que **divulgam o
intervalo de chaves e o endereço** para quem encontrar a chave. Pipeline
componível (recon → engine → validação → reporters), plugins drop-in,
checkpoint retomável e adaptação a motores dedicados.

> **Escopo**: só para desafios públicos (funds oferecidos a quem achar a
> chave) ou carteiras próprias. O framework não "quebra" criptografia — a
> viabilidade vem do intervalo reduzido do puzzle e do tempo de máquina.

## Arquitetura

```
puzzle.py            CLI (address | validate | split | search | onchain | run-adapter | plugins | run | demo)
puzzle/
  core.py            núcleo componível: Engine/Recon/Reporter + Registry + Pipeline
  plugin_loader.py   descoberta de extensões (builtin + plugins/ + ~/.btc-puzzle-agent)
  secp256k1.py       curva (soma afim, double-and-add, serialização)
  ripemd160.py       RIPEMD-160 puro (fallback quando OpenSSL não expõe)
  address.py         hash160, base58check, bech32, WIF, decodificação de endereços
  workplan.py        divisão determinística do range + checkpoint atômico
  search.py          motor de varredura (multiprocessing, P(k+1)=P(k)+G)
  onchain.py         consulta a exploradores públicos (base configurável)
  adapters.py        execução de motores externos + extração de candidatas
  plugins/           extensões builtin (cada arquivo é um plugin com register())
    python_engine    engine CPU com checkpoint retomável
    kangaroo_engine  Pollard's Kangaroo (pubkey exposta)
    keyhunt_engine   BSGS (só hash160)
    stub_engine      motor simulado para testar o encanamento
    blockstream_recon / mempool_recon   pubkey exposta + dados públicos
    console_reporter / jsonl_reporter / webhook_reporter
tests/
  test_pipeline.py   vetores RIPEMD-160/secp256k1/BIP173 + stub end-to-end
  test_plugins.py    descoberta, registro, pipeline e validação de candidatas
  fake_worker.py     motor simulado para testar adaptadores sem GPU
```

**Extensível por design**: todo ponto de variabilidade é um plugin
(engine/recon/reporter) solto em `plugins/` — builtin é plugin que veio no
pacote. A **validação é a única coisa não plugável** (regra de segurança).
Guia completo: [`docs/EXTENSIONS.md`](docs/EXTENSIONS.md).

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

# extensões disponíveis (engines / recons / reporters)
python3 puzzle.py plugins

# pipeline completo configurável (componível por agent.json)
cp agent.example.json agent.json   # edite alvo, range, engine, reporters
python3 puzzle.py run --config agent.json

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

# Instruções
- `docs/EXTENSIONS.md` — guia completo de extensões (engine/recon/reporter)
- `CONTRIBUTING.md` — regras de contribuição e testes
- `AGENT_PROMPT.md` — prompt para operar com agente de IA

# Extensões

```bash
python3 puzzle.py plugins    # lista engines/recons/reporters descobertos
```

Plugins drop-in: crie `plugins/meu_motor.py` com `register(registry)` —
o loader descobre builtin (`puzzle/plugins/`), projeto (`plugins/`) e
global (`~/.btc-puzzle-agent/plugins/`). Builtin é sobrescrito por plugin
de usuário com o mesmo `name`.

## Segurança

- A chave encontrada é sigilosa até você decidir o que fazer com ela
  (o CLI só imprime no seu terminal).
- Nenhuma transação é criada ou enviada pelo framework.
- A validação é feita no núcleo e não é plugável — toda candidata de
  qualquer engine deriva o endereço completo antes de virar "match".
- Checkpoint e logs ficam em disco local; não poste a chave em nenhum lugar
  sem decidir antes (fundos em puzzle virados ficam vulneráveis a snipers).

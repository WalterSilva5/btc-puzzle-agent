# Extensões do btc-puzzle-agent

O framework é **componível**: você monta um pipeline com `recon + engine +
reporters` — em código Python ou num `agent.json` — e estende qualquer um
dos três pontos soltando um `.py` num diretório de plugins.

> **Invariantes (não negociáveis, garantidos no núcleo):**
> 1. Toda candidata de *qualquer* engine passa pela **validação no núcleo**
>    (`Target.matches`: derivação completa pubkey → hash160 → endereço)
>    antes de virar "match". Nenhum plugin pode pular a validação.
> 2. Reporters falham sem derrubar o pipeline.
> 3. Nada envia transações.

## Visão geral

```
                ┌──────────────┐
 alvo ────────► │    Recon     │  blockstream | mempool | seu plugin
                └──────┬───────┘
                       │ pubkey exposta? info pública
                       ▼
                ┌──────────────┐
 range ───────► │    Engine    │  python | kangaroo | keyhunt | stub | seu plugin
                └──────┬───────┘
                       │ candidatas (ints)
                       ▼
                ┌──────────────┐
                │  VALIDAÇÃO   │  núcleo, não plugável (regra de segurança)
                └──────┬───────┘
                       │ eventos: match, rejected, progress, summary
                       ▼
                ┌──────────────┐
                │   Reporters  │  console | jsonl | webhook | seu plugin
                └──────────────┘
```

## Onde o loader procura plugins (nesta ordem)

1. `puzzle/plugins/` — builtin (todo builtin é um plugin como outro qualquer)
2. `<projeto>/plugins/` — drop-in do projeto
3. `~/.btc-puzzle-agent/plugins/` — drop-in global do usuário

Cada arquivo `.py` precisa expor uma função `register(registry)`.
Arquivos começando com `_` são ignorados. Plugin do usuário com o mesmo
`name` de um builtin o sobrescreve (registrar é última palavra).

## Escrevendo uma extensão

### Engine (motor de busca)

```python
# plugins/meu_motor.py
from puzzle.core import Engine


class MeuMotor(Engine):
    name = "meu_motor"
    description = "descrição curta para puzzle.py plugins"

    def run(self, target_info, start, end, options, progress=None):
        # target_info: {"address", "pubkey_hex", "target" (validador)}
        # retorno OBRIGATÓRIO: {'candidates': [int, ...], 'stats': {...}}
        ...
        progress({"unit_start": s, "unit_end": e, "found": None, "elapsed": 1.0})
        return {"candidates": [], "stats": {"cmd": [...]}}


def register(registry):
    registry.register_engine(MeuMotor)
```

- **Contrato**: só `{'candidates': [...], 'stats': {...}}`. As candidatas
  são ints (chaves privadas); o núcleo valida e reporta.
- Telemetria incremental: chame `progress({...})` — vira evento
  `engine.progress` para os reporters.
- Falhe alto (`RuntimeError` com instruções) quando a dependência externa
  não existir. Nunca falhe silencioso.
- Use `puzzle.adapters.extract_candidates` para extrair chaves de output
  textual de motores externos (ignora linhas de pubkey, falso positivo
  clássico do Kangaroo).

### Recon (reconhecimento)

```python
class MeuRecon(Recon):
    name = "meu_recon"
    description = "..."

    def resolve(self, address=None, pubkey_hex=None):
        # retorno: {"address", "pubkey_hex", "source", "format", "info"}
        # pode preencher pubkey_hex a partir de dados públicos (P2PK/P2TR)
        ...
```

### Reporter (observabilidade)

```python
class MeuReporter(Reporter):
    name = "meu_reporter"
    description = "..."

    def __init__(self, minha_opcao):      # opções vão para o construtor
        ...

    def report(self, event, payload):     # opções de engine vão para run()
        ...
```

Eventos emitidos pelo pipeline (payload entre chaves):

| Evento | Quando | Payload |
|---|---|---|
| `pipeline.start` | início | alvo, range, engine |
| `recon.pubkey_found` | recon achou pubkey exposta | pubkey_hex, source, format |
| `recon.done` | recon concluiu | info pública (saldo, txs) |
| `engine.start` | antes de varrer | engine, range |
| `engine.progress` | durante a varredura | unit, found, elapsed... |
| `candidates.found` | engine devolveu | count |
| `candidates.rejected` | validação rejeitou | count |
| `match` | **candidata validada** | key_hex, wif, p2pkh, p2wpkh |
| `pipeline.summary` | fim | counts, stats |

## Compondo por código

```python
from puzzle.plugin_loader import discover
from puzzle.core import Pipeline

pipeline = Pipeline(discover())
pipeline.use_recon("blockstream")
pipeline.use_engine("python", workers=24, unit_size=1 << 20,
                    checkpoint="progress.json", resume=True)
pipeline.use_reporter("console")
pipeline.use_reporter("jsonl", path="events.jsonl")
pipeline.set_target(address="1Alvo...", start=2 ** 64, end=2 ** 65 - 1)
result = pipeline.run()          # {'found': [chave...], 'candidates': [...]}
```

## Compondo por configuração (agent.json)

```json
{
  "target": {
    "address": "1...",
    "pubkey": null,
    "range": {"start": "0x8000000000000000", "end": "0xffffffffffffffff"}
  },
  "recon": {"name": "blockstream", "options": {}},
  "engine": {"name": "python",
             "options": {"workers": 24, "unit_size": 1000000,
                         "checkpoint": "progress.json", "resume": true}},
  "reporters": [
    {"name": "console"},
    {"name": "jsonl", "options": {"path": "events.jsonl"}},
    {"name": "webhook", "options": {"url": "https://meu-n8n/hook", "timeout": 10}}
  ]
}
```

```bash
python3 puzzle.py run --config agent.json
```

Números de range aceitam `"0x..."` ou decimal (como string). Se `address`
estiver configurado e `pubkey` não, o recon tenta achar a pubkey exposta
on-chain antes de escolher a estratégia.

## Inspeção

```bash
python3 puzzle.py plugins    # lista todas as extensões descobertas
```

## Testando sua extensão

```bash
python3 -m unittest tests.test_plugins -v
```

Padrão dos testes de plugin: use o stub (`stub`/`tests/fake_worker.py`) ou
um engine estático em memória para provar registro + pipeline + validação
sem GPU nem rede. Veja `tests/test_plugins.py`.

# Contribuindo

Objetivo do projeto: resolver desafios **públicos** de chave privada Bitcoin
(puzzle transactions — fundos oferecidos a quem encontrar a chave). Todo tipo
de contribuição é bem-vindo: adaptadores de motores, melhorias no motor CPU,
ferramentas de reconhecimento on-chain, otimizações, docs.

## Regras inegociáveis

1. **Toda chave reportada passa na validação.** Nenhuma ferramenta "acha" uma
   chave sem derivar o endereço de destino e conferir com o alvo
   (`puzzle.secp256k1.pubkey_point` + `puzzle.address`). Candidata não
   validada é bug, não solução.
2. **Nada de transações automáticas.** O framework nunca cria/envia
   transações. Ferramentas que geram a transação de saque devem fazer isso
   fora do framework, com o dono da chave no comando.
3. **Segredo até o fim.** Logs, checkpoints e issues não devem conter a
   chave encontrada antes da decisão do time (fundos de puzzle são
   snipados — quem vê a chave primeiro gasta primeiro).

## Como contribuir

### 1. Fork + branch

```bash
git clone https://github.com/WalterSilva5/btc-puzzle-agent.git
cd btc-puzzle-agent
git checkout -b feature/minha-ferramenta
```

### 2. Interface de extensão (o ponto de encaixe padrão)

Todo ponto de variabilidade é um **plugin**: solte um `.py` em `plugins/`
(ou `~/.btc-puzzle-agent/plugins/`) com uma função `register(registry)`.
Guia completo com exemplos e o contrato de cada interface:
**[`docs/EXTENSIONS.md`](docs/EXTENSIONS.md)**.

Resumo dos três pontos:

- **Engine** (como o range é varrido): implemente
  `run(target_info, start, end, options, progress) ->
  {'candidates': [int], 'stats': {...}}` — o núcleo valida tudo.
- **Recon** (reconhecimento on-chain): `resolve(address, pubkey_hex)` pode
  preencher a pubkey exposta (P2PK/P2TR) a partir de dados públicos.
- **Reporter** (observabilidade): `report(event, payload)` — eventos do
  pipeline, incluindo `match` (só depois da validação do núcleo).

### 3. Testes obrigatórios

```bash
python3 -m unittest tests.test_pipeline -v   # deve ficar 100% verde
```

- Teste novo para cada motor novo: pode usar o padrão do stub
  (`tests/fake_worker.py`) — o que importa é provar subprocess → extração →
  validação.
- Não dependa de rede nos testes unitários (fixtures fixas; rede só em
  comandos interativos como `onchain`).
- Vetores de teste usados no projeto: RIPEMD-160 (paper de
  Dobbertin/Bosselaers/Preneel + Wikipédia), secp256k1 (SEC 2 v2),
  endereço BIP-173, hash160 do bloco gênesis. **Atenção**: alguns vetores
  citados por aí estão errados (ex.: versões antigas do vetor de string
  vazia) — confirme sempre em duas fontes independentes.

### 4. Estilo

- Python stdlib puro (sem dependências) para o núcleo `puzzle/`; adaptadores
  podem documentar dependências externas no README da PR.
- Comentários explicam **comportamento e origem** (vetor, paper, motivo),
  não o que a linha faz de óbvio.
- Texto e commits em português; identificadores em inglês.

### 5. PR

- Descreva o que o motor/tool adiciona, os testes rodados e (se aplicável)
  o benchmark (`benchmarks/`).
- PRs que mudam a interface de validação exigem duas aprovações.

"""Núcleo componível: interfaces, registro e pipeline.

O framework tem três pontos de extensão — todos plugáveis, carregados de
puzzle/plugins (builtin) e de diretórios de usuário (plugins/, ~/.btc-puzzle-agent):

- Engine    — como o range é varrido (motor CPU, Kangaroo, keyhunt, stubs...)
- Recon     — reconhecimento do alvo (exploradores on-chain)
- Reporter  — para onde vão os eventos (console, JSONL, webhook)

O que NÃO é plugável, por decisão de segurança: a VALIDAÇÃO. Toda candidata
que sai de qualquer engine passa por Target.matches (derivação completa da
pubkey + hash160) antes de virar "match" — nenhum plugin pode pular isso.
"""

import sys
from abc import ABC, abstractmethod


# ---------------------------------------------------------------------------
# Interfaces de extensão
# ---------------------------------------------------------------------------

class Engine(ABC):
    """Varre um intervalo de chaves e devolve candidatas para validação."""

    name = ""
    description = ""

    @abstractmethod
    def run(self, target_info, start, end, options, progress=None):
        """Retorna {'candidates': [int, ...], 'stats': dict}.

        target_info: {'address': str|None, 'pubkey_hex': str|None,
                      'target': puzzle.search.Target}  — Target é o objeto de
        validação; engines usam para checar (mas o pipeline revalida sempre).
        progress: callback opcional(payload: dict) — telemetria incremental,
        nunca resultado.
        """


class Recon(ABC):
    """Enriquece o alvo com dados públicos (ex.: pubkey exposta on-chain)."""

    name = ""
    description = ""

    @abstractmethod
    def resolve(self, address=None, pubkey_hex=None):
        """Retorna dict com address/pubkey_hex (+info pública) atualizados."""


class Reporter(ABC):
    """Recebe eventos do pipeline (telemetria, candidatas, matches)."""

    name = ""
    description = ""

    @abstractmethod
    def report(self, event, payload):
        """Falhas de reporter não devem derrubar o pipeline (faça try/except)."""


# ---------------------------------------------------------------------------
# Registro de extensões
# ---------------------------------------------------------------------------

_KINDS = ("engine", "recon", "reporter")


class Registry:
    """Catálogo de extensões descobertas. Plugins chamam register_*."""

    def __init__(self):
        self._kinds = {kind: {} for kind in _KINDS}

    def register(self, kind, cls, name=None):
        if kind not in self._kinds:
            raise ValueError(f"tipo de extensão desconhecido: {kind}")
        name = name or getattr(cls, "name", None) or cls.__name__
        self._kinds[kind][name] = cls
        return cls

    def register_engine(self, cls, name=None):
        return self.register("engine", cls, name)

    def register_recon(self, cls, name=None):
        return self.register("recon", cls, name)

    def register_reporter(self, cls, name=None):
        return self.register("reporter", cls, name)

    def create(self, kind, name, **options):
        if name not in self._kinds[kind]:
            available = ", ".join(sorted(self._kinds[kind])) or "(nenhuma)"
            raise KeyError(
                f"extensão {kind}/{name} não registrada — disponíveis: {available}")
        return self._kinds[kind][name](**options)

    def listing(self):
        return {
            kind: {name: {"description": cls.description}
                   for name, cls in classes.items()}
            for kind, classes in self._kinds.items()
        }


# ---------------------------------------------------------------------------
# Pipeline componível
# ---------------------------------------------------------------------------

class Pipeline:
    """Conecta recon → engine → validação → reporters.

    Exemplo:
        reg = discover()
        p = Pipeline(reg)
        p.use_recon("blockstream")
        p.use_engine("python", workers=24, checkpoint="progress.json")
        p.use_reporter("console")
        p.use_reporter("jsonl", path="events.jsonl")
        p.set_target(address="1...", start=2**64, end=2**65 - 1)
        result = p.run()   # {'found': [int], ...}
    """

    def __init__(self, registry):
        self._registry = registry
        self._recon = None
        self._engine = None
        self._engine_name = None
        self._engine_options = {}
        self._reporters = []
        self.address = None
        self.pubkey_hex = None
        self.start = None
        self.end = None

    def use_recon(self, name, **options):
        self._recon = self._registry.create("recon", name, **options)
        return self

    def use_engine(self, name, **options):
        # Opções de engine vão para run(), não para o construtor —
        # engines não têm estado de configuração, reporters têm.
        self._engine = self._registry.create("engine", name)
        self._engine_name = name
        self._engine_options = dict(options)
        return self

    def use_reporter(self, name, **options):
        self._reporters.append(self._registry.create("reporter", name, **options))
        return self

    def set_target(self, address=None, pubkey_hex=None, start=None, end=None):
        self.address = address
        self.pubkey_hex = pubkey_hex
        self.start = start
        self.end = end
        return self

    # -- eventos ------------------------------------------------------------

    def _report(self, event, payload):
        for reporter in self._reporters:
            try:
                reporter.report(event, payload)
            except Exception as exc:  # reporter nunca derruba o pipeline
                print(f"[reporter/{reporter.name}] falhou: {exc}", file=sys.stderr)

    # -- execução ------------------------------------------------------------

    def _build_target(self):
        from puzzle.search import Target
        if self.pubkey_hex:
            return Target.from_pubkey_hex(self.pubkey_hex)
        if self.address:
            from puzzle.address import hash160_from_address
            return Target(hash160s=[hash160_from_address(self.address)])
        raise ValueError("alvo indefinido: configure address ou pubkey_hex")

    def run(self):
        from puzzle.address import addresses_from_privkey
        from puzzle.secp256k1 import pubkey_point

        self._report("pipeline.start", {
            "address": self.address,
            "pubkey_hex": self.pubkey_hex,
            "range": [self.start, self.end],
            "engine": self._engine_name,
        })

        # Recon: enriquece o alvo (ex.: achar pubkey exposta nos UTXOs).
        if self._recon is not None and self.address and not self.pubkey_hex:
            recon_out = self._recon.resolve(address=self.address)
            detected = recon_out.get("pubkey_hex")
            if detected and not self.pubkey_hex:
                self.pubkey_hex = detected
                self._report("recon.pubkey_found", {
                    "source": recon_out.get("source"),
                    "format": recon_out.get("format"),
                    "pubkey_hex": detected,
                })
            self._report("recon.done", {"info": recon_out.get("info", {})})

        target = self._build_target()
        target_info = {
            "address": self.address,
            "pubkey_hex": self.pubkey_hex,
            "target": target,
        }

        options = dict(self._engine_options)
        options["progress"] = lambda payload: self._report("engine.progress", payload)

        self._report("engine.start", {"engine": self._engine_name,
                                      "range": [self.start, self.end]})
        result = self._engine.run(target_info, self.start, self.end, options)

        candidates = result.get("candidates", [])
        self._report("candidates.found", {"count": len(candidates)})

        # VALIDAÇÃO (não plugável): derivação completa antes de qualquer relato.
        found = []
        for key in candidates:
            if target.matches(key, pubkey_point(key)):
                info = addresses_from_privkey(key)
                self._report("match", {
                    "key_hex": f"{key:064x}",
                    "wif": info["wif"],
                    "p2pkh": info["p2pkh"],
                    "p2wpkh": info["p2wpkh"],
                })
                found.append(key)
        if len(found) < len(candidates):
            self._report("candidates.rejected", {
                "count": len(candidates) - len(found)})

        summary = {
            "engine": self._engine_name,
            "range": [self.start, self.end],
            "candidates": len(candidates),
            "found_count": len(found),
            "stats": result.get("stats", {}),
        }
        self._report("pipeline.summary", summary)
        return {"found": found, "candidates": candidates,
                "stats": result.get("stats", {})}

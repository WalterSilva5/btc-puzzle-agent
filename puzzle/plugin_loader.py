"""Descoberta de extensões: builtin (puzzle/plugins) + diretórios de usuário.

Diretórios varridos, em ordem (plugin do usuário sobrescreve builtin pelo
mesmo name registrado por último):
1. puzzle/plugins/          (builtin, distribuído com o projeto)
2. <cwd>/plugins/           (drop-in do projeto)
3. ~/.btc-puzzle-agent/plugins/  (drop-in global do usuário)
4. diretórios extras passados em discover(extra_dirs=[...]) (testes/CI)

Cada arquivo .py precisa expor `register(registry)`.
"""

import importlib.util
import os
import sys

from puzzle.core import Registry

_BUILTIN_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "plugins")


def user_dirs():
    return [
        os.path.join(os.getcwd(), "plugins"),
        os.path.join(os.path.expanduser("~"), ".btc-puzzle-agent", "plugins"),
    ]


def _load_file(path):
    name = "puzzle_ext_" + os.path.splitext(os.path.basename(path))[0]
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # permite referências internas do plugin
    spec.loader.exec_module(module)
    return module


def discover(extra_dirs=()):
    """Carrega todos os plugins e devolve o Registry pronto para uso."""
    registry = Registry()
    seen = set()
    for directory in [_BUILTIN_DIR, *user_dirs(), *extra_dirs]:
        if not directory or not os.path.isdir(directory):
            continue
        directory = os.path.abspath(directory)
        if directory in seen:
            continue
        seen.add(directory)
        for filename in sorted(os.listdir(directory)):
            if not filename.endswith(".py") or filename.startswith("_"):
                continue
            module = _load_file(os.path.join(directory, filename))
            register = getattr(module, "register", None)
            if callable(register):
                register(registry)
    return registry

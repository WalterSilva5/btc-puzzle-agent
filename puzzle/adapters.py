"""Adaptadores para motores dedicados de busca (Kangaroo, keyhunt).

O motor Python (search.py) é correto mas lento. Para ranges reais use os
motores otimizados; este módulo orquestra a execução, extrai candidatas do
output e as devolve para validação no framework (obrigatória antes de
qualquer relato).

Ferramentas:
- JeanLucPons/Kangaroo — pubkey exposta (Pollard's Kangaroo, ECDLP)
- keyhunt (albertobsd) — só hash160 disponível (BSGS)
- stub de teste (tests/fake_worker.py) — prova o encanamento sem GPU
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

CANDIDATE_RE = re.compile(r"(?:0x)?([0-9a-fA-F]{64})")


def available_tools():
    """Binários no PATH (ou None quando ausentes)."""
    return {
        "kangaroo": shutil.which("Kangaroo") or shutil.which("kangaroo"),
        "keyhunt": shutil.which("keyhunt"),
        "python": sys.executable,
    }


def run_tool(cmd, timeout=None):
    """Executa o motor e captura stdout/stderr."""
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    return {
        "stdout": proc.stdout,
        "stderr": proc.stderr,
        "returncode": proc.returncode,
    }


def extract_candidates(text):
    """Extrai chaves privadas candidatas (hex de 64 dígitos) do output.

    Ignora linhas de pubkey (falso positivo clássico em output do Kangaroo).
    """
    candidates = []
    for line in text.splitlines():
        if "pubkey" in line.lower() or "compressed" in line.lower():
            continue
        if not re.search(r"[Kk]ey|PRIVATE|secret", line):
            continue
        for m in CANDIDATE_RE.finditer(line):
            value = int(m.group(1), 16)
            if value not in candidates:
                candidates.append(value)
    return candidates


def run_kangaroo(start, end, pubkey_hex, threads=8, timeout=None):
    """Varredura ECDLP com pubkey exposta (o caminho rápido dos puzzles)."""
    binary = available_tools()["kangaroo"]
    if not binary:
        raise RuntimeError(
            "Kangaroo não encontrado no PATH — compile "
            "https://github.com/JeanLucPons/Kangaroo e adicione ao PATH")
    cmd = [binary, "-range", f"{start:x}:{end:x}", "-pubkey", pubkey_hex,
           "-t", str(threads)]
    res = run_tool(cmd, timeout)
    res.update(cmd=cmd, candidates=extract_candidates(res["stdout"] + res["stderr"]))
    return res


def run_keyhunt(start, end, address, threads=8, mode="bsgs", timeout=None):
    """Varredura BSGS quando só há hash160 (endereço), sem pubkey exposta."""
    binary = available_tools()["keyhunt"]
    if not binary:
        raise RuntimeError(
            "keyhunt não encontrado no PATH — compile "
            "https://github.com/albertobsd/keyhunt e adicione ao PATH")
    with tempfile.TemporaryDirectory() as tmp:
        addrfile = os.path.join(tmp, "addresses.txt")
        outfile = os.path.join(tmp, "found.txt")
        with open(addrfile, "w") as f:
            f.write(address + "\n")
        cmd = [binary, "-m", mode, "-f", addrfile,
               "-r", f"{start:x}:{end:x}", "-n", str(threads), "-o", outfile]
        res = run_tool(cmd, timeout)
        text = res["stdout"] + res["stderr"]
        if os.path.exists(outfile):
            with open(outfile) as f:
                text += "\n" + f.read()
        res.update(cmd=cmd, candidates=extract_candidates(text))
    return res


def run_stub(start, end, planted, timeout=60):
    """Motor de teste (tests/fake_worker.py): prova o encanamento sem GPU."""
    worker = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "..", "tests", "fake_worker.py")
    cmd = [sys.executable, os.path.abspath(worker),
           "--start", str(start), "--end", str(end), "--planted", str(planted)]
    res = run_tool(cmd, timeout)
    res.update(cmd=cmd, candidates=extract_candidates(res["stdout"]))
    return res

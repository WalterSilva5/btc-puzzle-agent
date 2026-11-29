"""Divisão do intervalo do puzzle em unidades de trabalho retomáveis."""

import time


def split_range(start: int, end: int, unit_size: int):
    """Divide [start, end] em unidades contíguas de `unit_size` chaves.

    Retorna lista de dicts {index, start, end}. A divisão é determinística:
    o mesmo (start, end, unit_size) produz sempre as mesmas unidades, o que
    permite retomar a partir de um checkpoint por índice.
    """
    if unit_size < 1:
        raise ValueError("unit_size deve ser >= 1")
    if end < start:
        raise ValueError("end deve ser >= start")
    units = []
    index = 0
    cursor = start
    while cursor <= end:
        unit_end = min(cursor + unit_size - 1, end)
        units.append({"index": index, "start": cursor, "end": unit_end})
        cursor = unit_end + 1
        index += 1
    return units


def new_checkpoint(start: int, end: int, unit_size: int) -> dict:
    return {
        "range": [start, end],
        "unit_size": unit_size,
        "done": [],
        "found": None,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
        "updated_at": None,
    }


def save_checkpoint(path: str, checkpoint: dict) -> None:
    """Escrita atômica: tmp + rename, para sobreviver a interrupções."""
    checkpoint["updated_at"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json_dump(checkpoint, f)
    os_replace(tmp, path)


def json_dump(obj, f):
    import json
    json.dump(obj, f)


def os_replace(src, dst):
    import os
    os.replace(src, dst)

"""Leitura dos arquivos de configuração (config/*.yaml), com ${VARIAVEL} vindo do ambiente."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_VAR = re.compile(r"\$\{([A-Z0-9_]+)\}")


def raiz() -> Path:
    """Pasta do projeto: CX_HOME, ou a primeira pasta acima que tenha config/."""
    if os.environ.get("CX_HOME"):
        return Path(os.environ["CX_HOME"]).resolve()
    aqui = Path(__file__).resolve()
    for p in [Path.cwd(), *aqui.parents]:
        if (p / "config" / "modelo.yaml").exists():
            return p
    raise FileNotFoundError("Pasta config/ não encontrada; defina CX_HOME")


def _expandir(valor: Any) -> Any:
    if isinstance(valor, str):
        return _VAR.sub(lambda m: os.environ.get(m.group(1), ""), valor)
    if isinstance(valor, dict):
        return {k: _expandir(v) for k, v in valor.items()}
    if isinstance(valor, list):
        return [_expandir(v) for v in valor]
    return valor


@lru_cache(maxsize=None)
def carregar(nome: str) -> dict[str, Any]:
    with open(raiz() / "config" / f"{nome}.yaml", encoding="utf-8") as f:
        return _expandir(yaml.safe_load(f))


def caminho_dados(*partes: str) -> Path:
    base = Path(os.environ.get("CX_DATA", raiz() / "data"))
    return base.joinpath(*partes)


def caminho_banco() -> Path:
    return Path(os.environ.get("CX_DB", caminho_dados("central_cx.duckdb")))

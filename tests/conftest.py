"""Monta uma base fictícia pequena e roda o pipeline uma vez para todos os testes."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
os.environ.setdefault("CX_HOME", str(RAIZ))


@pytest.fixture(scope="session")
def ambiente(tmp_path_factory) -> dict:
    from central_cx import simulador

    dados = tmp_path_factory.mktemp("dados")
    tabelas = simulador.simular(n_clientes=260, seed=7)
    simulador.salvar({k: v for k, v in tabelas.items() if not k.startswith("gabarito/")}, dados / "raw")
    simulador.salvar({k: v for k, v in tabelas.items() if k.startswith("gabarito/")}, dados)
    os.environ["CX_DATA"] = str(dados)
    os.environ["CX_DB"] = str(dados / "teste.duckdb")

    from central_cx import pipeline
    resultado = pipeline.executar(diretorio_csv=dados / "raw")
    return {"dados": dados, "resultado": resultado}

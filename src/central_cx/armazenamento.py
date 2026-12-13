"""Banco do protótipo (DuckDB, um arquivo só).

O pipeline escreve num arquivo temporário e troca no fim, então a API e o painel nunca leem um
banco pela metade. Em produção, o mesmo esquema vai para o PostgreSQL.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd


def salvar(tabelas: dict[str, pd.DataFrame], caminho: Path) -> None:
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tmp = caminho.with_suffix(".tmp")
    if tmp.exists():
        tmp.unlink()
    con = duckdb.connect(str(tmp))
    try:
        for nome, df in tabelas.items():
            df = df.copy()
            for col in df.columns:
                if df[col].map(lambda v: isinstance(v, (dict, list))).any():
                    df[col] = df[col].map(lambda v: json.dumps(v, ensure_ascii=False, default=str))
            con.register("_df", df)
            con.execute(f'CREATE TABLE "{nome}" AS SELECT * FROM _df')
            con.unregister("_df")
    finally:
        con.close()
    os.replace(tmp, caminho)


def abrir(caminho: Path) -> duckdb.DuckDBPyConnection:
    if not caminho.exists():
        raise FileNotFoundError(f"Banco não encontrado em {caminho}. Rode: python -m central_cx.pipeline")
    return duckdb.connect(str(caminho), read_only=True)


def consultar(caminho: Path, sql: str, params: list[Any] | None = None) -> pd.DataFrame:
    con = abrir(caminho)
    try:
        return con.execute(sql, params or []).df()
    finally:
        con.close()


def documento(caminho: Path, chave: str) -> Any:
    df = consultar(caminho, "SELECT valor FROM documentos WHERE chave = ?", [chave])
    return json.loads(df["valor"].iloc[0]) if len(df) else None

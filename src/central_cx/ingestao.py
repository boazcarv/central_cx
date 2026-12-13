"""Extrai de todas as fontes, junta no modelo canônico e valida."""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

from . import canonico
from .connectors import Conector, montar_conectores

log = logging.getLogger(__name__)


def extrair_tudo(conectores: list[Conector] | None = None, diretorio_csv: Path | None = None
                 ) -> tuple[dict[str, pd.DataFrame], canonico.RelatorioQualidade]:
    conectores = conectores or montar_conectores(diretorio_csv=diretorio_csv)
    brutas: dict[str, list[pd.DataFrame]] = {}
    for c in conectores:
        for tabela, df in c.extrair().items():
            if df is not None and not df.empty:
                brutas.setdefault(tabela, []).append(df)
                log.info("%s -> %s: %d linhas", c.nome, tabela, len(df))
    juntas = {t: pd.concat(dfs, ignore_index=True) for t, dfs in brutas.items()}
    return canonico.validar(juntas)

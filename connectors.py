"""Source adapters used by the prototype ingestion pipeline.

The CSV adapter is active for the fictional challenge data. Production REST and
webhook adapters intentionally are not implemented in this prototype.
"""
from __future__ import annotations

from pathlib import Path
from typing import Protocol

import pandas as pd


SOURCE_FILES = {
    "bitrix_empresas": "bitrix_empresas.csv",
    "bitrix_pontos": "bitrix_pontos.csv",
    "bitrix_chamados_suporte": "bitrix_chamados_suporte.csv",
    "bitrix_cancelamentos": "bitrix_cancelamentos.csv",
    "bitrix_faturamento": "bitrix_faturamento.csv",
    "omie_clientes": "omie_clientes.csv",
    "omie_contas_receber": "omie_contas_receber.csv",
    "zabbix_eventos": "zabbix_eventos.csv",
}


class SourceConnector(Protocol):
    """Interface consumed by the ingestion/build step."""

    def read(self, source: str) -> pd.DataFrame:
        """Return one source table as a dataframe."""
        ...


class CsvConnector:
    """Read the fictional source tables from a directory of UTF-8 CSV files.

    CSV columns and values are preserved as supplied; type normalization and
    canonical joins are performed by the downstream feature builder.
    """

    def __init__(
        self,
        directory: str | Path,
        files: dict[str, str] | None = None,
        *,
        encoding: str = "utf-8-sig",
        separator: str = ",",
    ) -> None:
        self.directory = Path(directory).expanduser().resolve()
        self.files = dict(files or SOURCE_FILES)
        self.encoding = encoding
        self.separator = separator

    def read(self, source: str) -> pd.DataFrame:
        if source not in self.files:
            raise KeyError(f"Fonte CSV não cadastrada: {source}")
        path = (self.directory / self.files[source]).resolve()
        if self.directory not in path.parents:
            raise ValueError("O caminho da fonte deve permanecer dentro do diretório configurado.")
        if not path.is_file():
            raise FileNotFoundError(f"Arquivo CSV da fonte '{source}' não encontrado: {path}")
        return pd.read_csv(
            path,
            sep=self.separator,
            encoding=self.encoding,
            low_memory=False,
        )

    def read_all(self) -> dict[str, pd.DataFrame]:
        """Load all registered source tables; fail fast if any is missing."""
        return {name: self.read(name) for name in self.files}

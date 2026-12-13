"""Contrato comum dos conectores.

Cada sistema (Bitrix24, Omie, Zabbix) tem um Conector, que sabe traduzir os campos daquele
sistema para o modelo canônico. O Conector não sabe de onde os registros vêm: isso é papel do
Transporte. Hoje o transporte lê CSV; amanhã chama a API. Os nomes de campo são os mesmos nos
dois casos, então trocar a fonte não muda a tradução.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Protocol

import pandas as pd

TZ_LOCAL = "America/Fortaleza"


class Transporte(Protocol):
    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        """Devolve os registros brutos de um recurso (ex.: "empresas", "problemas")."""
        ...


class TransporteCsv:
    """Lê <diretorio>/<recurso>.csv. Todos os valores chegam como texto, como numa API."""

    def __init__(self, diretorio: Path | str):
        self.diretorio = Path(diretorio)

    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        caminho = self.diretorio / f"{recurso}.csv"
        if not caminho.exists():
            return []
        df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
        return df.to_dict("records")


class TransporteXlsx:
    """Lê as planilhas Excel do pacote oficial do desafio."""

    ARQUIVOS = {
        "empresas": "bitrix_empresas.xlsx",
        "pontos": "bitrix_pontos.xlsx",
        "chamados": "bitrix_chamados_suporte.xlsx",
        "cancelamentos": "bitrix_cancelamentos.xlsx",
        "faturamento": "bitrix_faturamento.xlsx",
        "clientes": "omie_clientes.xlsx",
        "contas_receber": "omie_contas_receber.xlsx",
        "eventos": "zabbix_eventos.xlsx",
    }

    def __init__(self, diretorio: Path | str):
        self.diretorio = Path(diretorio) / "dados"
        self._cache: dict[str, pd.DataFrame] = {}

    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        arquivo = self.ARQUIVOS.get(recurso)
        if not arquivo:
            return []
        if recurso not in self._cache:
            caminho = self.diretorio / arquivo
            if not caminho.exists():
                return []
            self._cache[recurso] = pd.read_excel(caminho)
        df = self._cache[recurso].copy()
        df = df.where(pd.notna(df), "")
        return df.astype(object).to_dict("records")


class Conector(ABC):
    nome: str = ""
    fornece: tuple[str, ...] = ()

    def __init__(self, transporte: Transporte):
        self.transporte = transporte

    @abstractmethod
    def extrair(self) -> dict[str, pd.DataFrame]:
        """Devolve tabelas já no modelo canônico (nomes de coluna de canonico.ESQUEMA)."""


# ---- Conversões de formato usadas pelos conectores ----

def data_iso_local(s: pd.Series) -> pd.Series:
    """ISO 8601 com fuso (ex.: 2026-03-10T14:00:00-03:00) -> horário local sem fuso."""
    s = s.replace("", None)
    return pd.to_datetime(s, utc=True, errors="coerce").dt.tz_convert(TZ_LOCAL).dt.tz_localize(None)


def data_unix_local(s: pd.Series) -> pd.Series:
    """Timestamp Unix (segundos, UTC); 0 ou vazio = sem data."""
    n = pd.to_numeric(s, errors="coerce")
    n = n.where(n > 0)
    return pd.to_datetime(n, unit="s", utc=True).dt.tz_convert(TZ_LOCAL).dt.tz_localize(None)


def data_br(s: pd.Series) -> pd.Series:
    """dd/mm/aaaa."""
    return pd.to_datetime(s.replace("", None), format="%d/%m/%Y", errors="coerce")


def dinheiro_bitrix(s: pd.Series) -> pd.Series:
    """Campo monetário do Bitrix24: "1234.50|BRL"."""
    return pd.to_numeric(s.astype(str).str.split("|").str[0], errors="coerce")

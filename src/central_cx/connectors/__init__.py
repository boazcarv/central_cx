"""Monta os conectores conforme config/fontes.yaml (modo csv ou api)."""

from __future__ import annotations

from pathlib import Path

from ..config import carregar, raiz
from .base import Conector, TransporteCsv, TransporteXlsx
from .bitrix24 import Bitrix24Api, Bitrix24Conector
from .omie import OmieApi, OmieConector
from .zabbix import ZabbixApi, ZabbixConector

__all__ = ["Conector", "montar_conectores"]


def montar_conectores(fontes: dict | None = None, diretorio_csv: Path | None = None) -> list[Conector]:
    fontes = fontes or carregar("fontes")
    if diretorio_csv is not None:
        base = diretorio_csv
        return [Bitrix24Conector(TransporteCsv(base / "bitrix24")),
                OmieConector(TransporteCsv(base / "omie")),
                ZabbixConector(TransporteCsv(base / "zabbix"))]
    if fontes.get("modo", "csv") == "api":
        api = fontes["api"]
        return [Bitrix24Conector(Bitrix24Api(api["bitrix24"])),
                OmieConector(OmieApi(api["omie"])),
                ZabbixConector(ZabbixApi(api["zabbix"]))]
    if fontes.get("modo") == "xlsx":
        base = raiz() / fontes["xlsx"]["diretorio"]
        transporte = TransporteXlsx(base)
        return [Bitrix24Conector(transporte),
                OmieConector(transporte),
                ZabbixConector(transporte)]
    base = diretorio_csv or (raiz() / fontes["csv"]["diretorio"])
    return [Bitrix24Conector(TransporteCsv(base / "bitrix24")),
            OmieConector(TransporteCsv(base / "omie")),
            ZabbixConector(TransporteCsv(base / "zabbix"))]

"""Carga e normalização dos dados brutos (data/raw/*.xlsx).

Regras aplicadas:
- Todas as datas viram ``datetime64[ns, America/Fortaleza]``.
  * Bitrix24: ISO-8601 com offset -> convertido para America/Fortaleza.
  * Omie: ``DD/MM/YYYY`` (sem hora) -> meia-noite local de America/Fortaleza.
  * Zabbix: ``clock`` (Unix, segundos, UTC) -> America/Fortaleza.
- Chaves de join normalizadas: CNPJ só dígitos (14), Etiqueta em caixa alta sem espaços,
  IDs como inteiros (Int64).
- Nenhum registro é descartado aqui: o corte (CUTOFF) é aplicado/sinalizado pelos
  consumidores, para que a auditoria possa contar o que ficou fora.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
INTERIM = ROOT / "data" / "interim"
REPORTS = ROOT / "reports"

TZ = "America/Fortaleza"
CUTOFF = pd.Timestamp("2026-08-31 23:59:59", tz=TZ)

TABLES = [
    "bitrix_empresas",
    "bitrix_pontos",
    "bitrix_chamados_suporte",
    "bitrix_cancelamentos",
    "bitrix_faturamento",
    "omie_clientes",
    "omie_contas_receber",
    "zabbix_eventos",
]

# Colunas de data por tabela e formato de origem.
BITRIX_ISO = {
    "bitrix_empresas": ["Criado em"],
    "bitrix_pontos": ["Data Início Contrato", "Data Fim Contrato", "Criado em"],
    "bitrix_chamados_suporte": ["[Suporte] - Prazo (SLA)", "Data Criação do Ticket", "Data de fechamento"],
    "bitrix_cancelamentos": ["Criado em", "[Sugerido] Data efetiva da desativação"],
}
DMY = {
    "bitrix_faturamento": ["Vigência Início", "Vigência Fim", "Competência a Faturar", "Data Vencimento Fatura"],
    "omie_contas_receber": ["data_emissao", "data_registro", "data_vencimento", "data_previsao", "data_pagamento"],
}

INT_KEYS = {
    "bitrix_empresas": ["ID"],
    "bitrix_pontos": ["ID", "Cliente (ID da empresa)"],
    "bitrix_chamados_suporte": ["ID", "Cliente (ID da empresa)", "Pontos (ID do ponto)"],
    "bitrix_cancelamentos": ["ID", "Cliente (ID da empresa)"],
    "bitrix_faturamento": ["ID", "Cliente (ID da empresa)", "Número NFCom"],
    "omie_clientes": ["codigo_cliente_omie"],
    "omie_contas_receber": ["codigo_lancamento_omie", "codigo_cliente_fornecedor", "numero_documento_fiscal"],
    "zabbix_eventos": ["eventid", "objectid", "clock", "value", "acknowledged", "severity", "r_eventid"],
}


def digits(s: pd.Series) -> pd.Series:
    return s.astype("string").str.replace(r"\D", "", regex=True)


def norm_tag(s: pd.Series) -> pd.Series:
    return s.astype("string").str.strip().str.upper()


def cnpj_valido(cnpj: str | None) -> bool:
    """Valida dígitos verificadores de um CNPJ (somente dígitos)."""
    if not isinstance(cnpj, str) or len(cnpj) != 14 or cnpj == cnpj[0] * 14:
        return False
    nums = [int(c) for c in cnpj]
    for pos in (12, 13):
        pesos = list(range(pos - 7, 1, -1)) + list(range(9, 1, -1))
        resto = sum(n * p for n, p in zip(nums[:pos], pesos)) % 11
        if nums[pos] != (0 if resto < 2 else 11 - resto):
            return False
    return True


def parse_bitrix(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="ISO8601", utc=True, errors="coerce").dt.tz_convert(TZ)


def parse_dmy(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s, format="%d/%m/%Y", errors="coerce").dt.tz_localize(TZ)


def parse_unix(s: pd.Series) -> pd.Series:
    return pd.to_datetime(s.astype("int64"), unit="s", utc=True).dt.tz_convert(TZ)


def load_raw(name: str) -> pd.DataFrame:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return pd.read_excel(RAW / f"{name}.xlsx", dtype=str)


def offsets_bitrix(s: pd.Series) -> pd.Series:
    """Offsets de fuso declarados nas strings ISO (auditoria)."""
    return s.dropna().astype(str).str.extract(r"([+-]\d{2}:\d{2}|Z)$")[0].fillna("sem offset")


def normalize(name: str, df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Retorna dataframe normalizado + estatísticas de parsing de datas."""
    df = df.copy()
    stats: dict[str, dict] = {}
    for c in INT_KEYS.get(name, []):
        df[c] = pd.to_numeric(df[c], errors="coerce").astype("Int64")

    def _track(col, raw, parsed, fmt):
        stats[col] = {
            "formato": fmt,
            "preenchidos": int(raw.notna().sum()),
            "falha_parse": int((raw.notna() & parsed.isna()).sum()),
            "min": parsed.min(),
            "max": parsed.max(),
            "apos_corte": int((parsed > CUTOFF).sum()),
        }

    for c in BITRIX_ISO.get(name, []):
        raw = df[c]
        df[c] = parse_bitrix(raw)
        _track(c, raw, df[c], "ISO-8601 (Bitrix24)")
        stats[c]["offsets"] = offsets_bitrix(raw).value_counts().to_dict()
    for c in DMY.get(name, []):
        raw = df[c]
        df[c] = parse_dmy(raw)
        _track(c, raw, df[c], "DD/MM/YYYY (Omie/Faturamento)")

    if name == "zabbix_eventos":
        df["ts"] = parse_unix(df["clock"])
        _track("clock", df["clock"], df["ts"], "Unix UTC (Zabbix)")
        df["etiqueta_norm"] = norm_tag(df["tag_CODIGO_INTEGRACAO_PONTO_ACESSO"])
    if name == "bitrix_pontos":
        df["etiqueta_norm"] = norm_tag(df["Etiqueta"])
        df["SLA (Em minutos)"] = pd.to_numeric(df["SLA (Em minutos)"], errors="coerce")
    if name == "bitrix_empresas":
        df["cnpj_norm"] = digits(df["CNPJ"])
    if name == "bitrix_faturamento":
        df["cnpj_norm"] = digits(df["CNPJ Faturamento"])
        df["Valor Bruto da Nota"] = pd.to_numeric(df["Valor Bruto da Nota"], errors="coerce")
        df["Quantidade de pontos faturados"] = pd.to_numeric(df["Quantidade de pontos faturados"], errors="coerce")
    if name == "omie_clientes":
        df["cnpj_norm"] = digits(df["cnpj_cpf"])
    if name == "omie_contas_receber":
        df["valor_documento"] = pd.to_numeric(df["valor_documento"], errors="coerce")
    if name == "bitrix_cancelamentos":
        df["[Sugerido] Valor mensal impactado"] = pd.to_numeric(df["[Sugerido] Valor mensal impactado"], errors="coerce")
        df["pontos_ids"] = df["[Cancelamento] - Pontos"].fillna("").map(
            lambda v: [int(x) for x in re.split(r"[;,\s]+", v) if x.strip().isdigit()]
        )
    return df, stats


def load_all() -> tuple[dict[str, pd.DataFrame], dict[str, pd.DataFrame], dict[str, dict]]:
    raw, norm, stats = {}, {}, {}
    for t in TABLES:
        raw[t] = load_raw(t)
        norm[t], stats[t] = normalize(t, raw[t])
    return raw, norm, stats

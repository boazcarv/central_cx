"""Modelo canônico: o formato único que o resto do sistema entende, seja qual for a fonte.

cliente ─┬─ pontos ── quedas
         ├─ chamados
         ├─ pagamentos
         └─ cancelamentos
"""

from __future__ import annotations

from dataclasses import dataclass, field

import pandas as pd

ESQUEMA: dict[str, dict[str, str]] = {
    "clientes": {
        "cliente_id": "Int64", "nome": "string", "empresa_grupo": "string", "segmento": "string",
        "tipo": "string", "cidade": "string", "inicio_contrato": "datetime64[ns]",
        "prazo_meses": "Int64", "mensalidade": "float64",
    },
    "pontos": {
        "ponto_id": "Int64", "cliente_id": "Int64", "nome": "string", "tipo": "string", "host": "string",
    },
    "quedas": {
        "evento_id": "Int64", "ponto_id": "Int64", "cliente_id": "Int64", "descricao": "string",
        "tipo": "string", "severidade": "string", "inicio": "datetime64[ns]", "fim": "datetime64[ns]",
    },
    "chamados": {
        "chamado_id": "Int64", "cliente_id": "Int64", "ponto_host": "string", "categoria": "string",
        "prioridade": "string", "canal": "string", "aberto_em": "datetime64[ns]",
        "fechado_em": "datetime64[ns]", "reaberto": "boolean", "csat": "float64",
    },
    "pagamentos": {
        "fatura_id": "Int64", "cliente_id": "Int64", "emissao": "datetime64[ns]",
        "vencimento": "datetime64[ns]", "valor": "float64", "pago_em": "datetime64[ns]",
    },
    "cancelamentos": {
        "cancelamento_id": "Int64", "cliente_id": "Int64", "solicitado_em": "datetime64[ns]",
        "motivo": "string", "canal": "string",
    },
}

CHAVES = {"clientes": "cliente_id", "pontos": "ponto_id", "quedas": "evento_id", "chamados": "chamado_id",
          "pagamentos": "fatura_id", "cancelamentos": "cancelamento_id"}

OBRIGATORIOS = {
    "clientes": ["cliente_id", "inicio_contrato", "mensalidade"],
    "pontos": ["ponto_id", "cliente_id"],
    "quedas": ["evento_id", "cliente_id", "inicio"],
    "chamados": ["chamado_id", "cliente_id", "aberto_em"],
    "pagamentos": ["fatura_id", "cliente_id", "vencimento", "valor"],
    "cancelamentos": ["cancelamento_id", "cliente_id", "solicitado_em"],
}


@dataclass
class RelatorioQualidade:
    linhas: dict[str, int] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)

    def avisar(self, msg: str) -> None:
        self.avisos.append(msg)

    def como_dict(self) -> dict:
        return {"linhas": self.linhas, "avisos": self.avisos}


def vazio(tabela: str) -> pd.DataFrame:
    return pd.DataFrame({c: pd.Series(dtype=t) for c, t in ESQUEMA[tabela].items()})


def _converter(df: pd.DataFrame, tabela: str) -> pd.DataFrame:
    df = df.copy()
    for col, tipo in ESQUEMA[tabela].items():
        if col not in df.columns:
            df[col] = pd.Series([pd.NA] * len(df), dtype="object")
        if tipo.startswith("datetime"):
            df[col] = pd.to_datetime(df[col], errors="coerce").astype("datetime64[ns]")
        elif tipo == "Int64":
            df[col] = pd.to_numeric(df[col], errors="coerce").round().astype("Int64")
        elif tipo == "float64":
            df[col] = pd.to_numeric(df[col], errors="coerce").astype("float64")
        elif tipo == "boolean":
            df[col] = df[col].astype("boolean")
        else:
            df[col] = df[col].astype("string")
    return df[list(ESQUEMA[tabela])]


def validar(tabelas: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], RelatorioQualidade]:
    """Converte tipos, remove linhas sem campos obrigatórios, duplicadas ou sem cliente conhecido."""
    rel = RelatorioQualidade()
    out: dict[str, pd.DataFrame] = {}
    for nome in ESQUEMA:
        df = tabelas.get(nome)
        if df is None:
            rel.avisar(f"{nome}: nenhuma fonte forneceu esta tabela")
            out[nome] = vazio(nome)
            continue
        df = _converter(df, nome)
        n0 = len(df)
        df = df.dropna(subset=OBRIGATORIOS[nome])
        if len(df) < n0:
            rel.avisar(f"{nome}: {n0 - len(df)} linhas sem campo obrigatório foram descartadas")
        n1 = len(df)
        df = df.drop_duplicates(subset=[CHAVES[nome]], keep="last")
        if len(df) < n1:
            rel.avisar(f"{nome}: {n1 - len(df)} linhas duplicadas foram descartadas")
        out[nome] = df.reset_index(drop=True)

    ids = set(out["clientes"]["cliente_id"].dropna().astype(int))
    for nome in ESQUEMA:
        if nome == "clientes":
            continue
        df = out[nome]
        orfas = ~df["cliente_id"].isin(ids)
        if orfas.any():
            rel.avisar(f"{nome}: {int(orfas.sum())} linhas com cliente desconhecido foram descartadas")
            out[nome] = df[~orfas].reset_index(drop=True)
    rel.linhas = {k: len(v) for k, v in out.items()}
    return out, rel


def categoria_motivo(motivo: str | None, mapa: dict[str, list[str]]) -> str:
    texto = (motivo or "").lower()
    for categoria, palavras in mapa.items():
        if any(p in texto for p in palavras):
            return categoria
    return "Outros"

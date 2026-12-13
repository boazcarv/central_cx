"""Bitrix24 (CRM): clientes, chamados e cancelamentos.

Recursos e métodos REST correspondentes:
- empresas       -> crm.company.list   (campos personalizados UF_CRM_*)
- chamados       -> crm.item.list      (processo inteligente "Chamados", entityTypeId configurável)
- cancelamentos  -> crm.deal.list      (negócios do funil "Cancelamentos", CATEGORY_ID configurável)

Os nomes dos campos personalizados (UF_CRM_..., ufCrm...) devem ser confirmados com o time
do Grupo Interjato; basta ajustar o mapeamento em _mapear_*.
"""

from __future__ import annotations

from typing import Any

import httpx
import pandas as pd

from .base import Conector, data_iso_local, dinheiro_bitrix


def _texto_coluna(df: pd.DataFrame, *nomes: str) -> pd.Series:
    for nome in nomes:
        if nome in df.columns:
            return df[nome]
    return pd.Series([""] * len(df), index=df.index)


def _mensalidade_por_cliente(faturamento: pd.DataFrame) -> dict:
    if faturamento is None or faturamento.empty:
        return {}
    cliente = _texto_coluna(faturamento, "Cliente (ID da empresa)")
    competencia = pd.to_datetime(
        _texto_coluna(faturamento, "Competência a Faturar"), format="%d/%m/%Y", errors="coerce")
    valor = pd.to_numeric(_texto_coluna(faturamento, "Valor Bruto da Nota"), errors="coerce")
    aux = pd.DataFrame({"cliente": pd.to_numeric(cliente, errors="coerce"), "competencia": competencia, "valor": valor})
    aux = aux.dropna(subset=["cliente", "competencia", "valor"]).sort_values("competencia")
    if aux.empty:
        return {}
    return aux.drop_duplicates("cliente", keep="last").set_index("cliente")["valor"].to_dict()


class Bitrix24Api:
    """Transporte via webhook de entrada do Bitrix24, com paginação por "start"/"next"."""

    METODOS = {
        "empresas": ("crm.company.list", lambda c: {"filter": {"COMPANY_TYPE": "CUSTOMER"},
                                                    "select": ["ID", "TITLE", "COMPANY_TYPE", "INDUSTRY",
                                                               "ADDRESS_CITY", "UF_CRM_*"]}),
        "chamados": ("crm.item.list", lambda c: {"entityTypeId": c["chamados_entity_type_id"], "select": ["*"]}),
        "cancelamentos": ("crm.deal.list", lambda c: {"filter": {"CATEGORY_ID": c["cancelamentos_category_id"]},
                                                      "select": ["*", "UF_CRM_*"]}),
    }

    def __init__(self, config: dict[str, Any], cliente: httpx.Client | None = None):
        self.config = config
        self.url = config["webhook_url"].rstrip("/") + "/"
        self.http = cliente or httpx.Client(timeout=30)

    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        metodo, params = self.METODOS[recurso]
        corpo = params(self.config)
        registros: list[dict[str, Any]] = []
        inicio: int | None = 0
        while inicio is not None:
            r = self.http.post(f"{self.url}{metodo}.json", json={**corpo, "start": inicio})
            r.raise_for_status()
            dados = r.json()
            resultado = dados.get("result", [])
            if isinstance(resultado, dict):  # crm.item.list devolve {"items": [...]}
                resultado = resultado.get("items", [])
            registros.extend({k: "" if v is None else str(v) for k, v in item.items()} for item in resultado)
            inicio = dados.get("next")
        return registros


class Bitrix24Conector(Conector):
    nome = "bitrix24"
    fornece = ("clientes", "chamados", "cancelamentos")

    def extrair(self) -> dict[str, pd.DataFrame]:
        try:
            faturamento = pd.DataFrame(self.transporte.buscar("faturamento"))
        except (KeyError, AttributeError):
            faturamento = pd.DataFrame()
        return {
            "clientes": self._mapear_empresas(
                pd.DataFrame(self.transporte.buscar("empresas")), faturamento),
            "chamados": self._mapear_chamados(pd.DataFrame(self.transporte.buscar("chamados"))),
            "cancelamentos": self._mapear_cancelamentos(pd.DataFrame(self.transporte.buscar("cancelamentos"))),
        }

    @staticmethod
    def _mapear_empresas(df: pd.DataFrame, faturamento: pd.DataFrame | None = None) -> pd.DataFrame:
        if df.empty:
            return df
        oficial = "Nome da empresa" in df.columns
        if oficial:
            mensalidades = _mensalidade_por_cliente(
                faturamento if faturamento is not None else pd.DataFrame())
            cliente_id = pd.to_numeric(_texto_coluna(df, "ID"), errors="coerce")
            inicio = pd.to_datetime(
                _texto_coluna(df, "Criado em").replace("", None),
                utc=True, errors="coerce").dt.tz_convert("America/Fortaleza").dt.tz_localize(None)
            tipo = _texto_coluna(df, "Tipo de contrato")
            tipo = tipo.mask(tipo.eq("") | tipo.isna(),
                             _texto_coluna(df, "Segmento da Empresa").str.replace("B2G", "Público", regex=False)
                             .str.replace("B2B", "Privado", regex=False))
            return pd.DataFrame({
                "cliente_id": cliente_id,
                "nome": _texto_coluna(df, "Nome da empresa"),
                "empresa_grupo": _texto_coluna(df, "Empresa do Contrato"),
                "segmento": _texto_coluna(df, "Área de atuação Empresa"),
                "tipo": tipo,
                "cidade": _texto_coluna(df, "Município"),
                "inicio_contrato": inicio,
                "prazo_meses": pd.Series([12] * len(df), dtype="Int64"),
                "mensalidade": cliente_id.map(mensalidades),
            })
        return pd.DataFrame({
            "cliente_id": df["ID"],
            "nome": df["TITLE"],
            "empresa_grupo": df.get("UF_CRM_EMPRESA_GRUPO"),
            "segmento": df.get("INDUSTRY"),
            "tipo": df.get("UF_CRM_TIPO_CLIENTE"),
            "cidade": df.get("ADDRESS_CITY"),
            "inicio_contrato": data_iso_local(df["UF_CRM_INICIO_CONTRATO"]),
            "prazo_meses": pd.to_numeric(df.get("UF_CRM_PRAZO_MESES"), errors="coerce"),
            "mensalidade": dinheiro_bitrix(df["UF_CRM_MENSALIDADE"]),
        })

    @staticmethod
    def _mapear_chamados(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        if "Data Criação do Ticket" in df.columns:
            aberto = pd.to_datetime(
                _texto_coluna(df, "Data Criação do Ticket").replace("", None),
                utc=True, errors="coerce").dt.tz_convert("America/Fortaleza").dt.tz_localize(None)
            fechado = pd.to_datetime(
                _texto_coluna(df, "Data de fechamento").replace("", None),
                utc=True, errors="coerce").dt.tz_convert("America/Fortaleza").dt.tz_localize(None)
            titulo = _texto_coluna(df, "Título").fillna("").str.lower()
            ponto = _texto_coluna(df, "Pontos (ID do ponto)")
            return pd.DataFrame({
                "chamado_id": pd.to_numeric(_texto_coluna(df, "ID"), errors="coerce"),
                "cliente_id": pd.to_numeric(_texto_coluna(df, "Cliente (ID da empresa)"), errors="coerce"),
                "ponto_host": ponto.astype(str).replace("", None),
                "categoria": _texto_coluna(df, "[Suporte] - Problema"),
                "prioridade": pd.Series([pd.NA] * len(df), dtype="object"),
                "canal": _texto_coluna(df, "[Suporte] Escalonamento"),
                "aberto_em": aberto,
                "fechado_em": fechado,
                "reaberto": titulo.str.contains("negócio repetido"),
                "csat": pd.Series([None] * len(df), dtype="float64"),
            })
        return pd.DataFrame({
            "chamado_id": df["id"],
            "cliente_id": df["companyId"],
            "ponto_host": df.get("ufCrmPontoHost"),
            "categoria": df.get("ufCrmCategoria"),
            "prioridade": df.get("ufCrmPrioridade"),
            "canal": df.get("ufCrmCanal"),
            "aberto_em": data_iso_local(df["createdTime"]),
            "fechado_em": data_iso_local(df["ufCrmFechadoEm"]),
            "reaberto": df.get("ufCrmReaberto", "N").eq("Y"),
            "csat": pd.to_numeric(df.get("ufCrmCsat"), errors="coerce"),
        })

    @staticmethod
    def _mapear_cancelamentos(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        if "Criado em" in df.columns:
            solicitado = pd.to_datetime(
                _texto_coluna(df, "Criado em").replace("", None),
                utc=True, errors="coerce").dt.tz_convert("America/Fortaleza").dt.tz_localize(None)
            return pd.DataFrame({
                "cancelamento_id": pd.to_numeric(_texto_coluna(df, "ID"), errors="coerce"),
                "cliente_id": pd.to_numeric(
                    _texto_coluna(df, "Cliente (ID da empresa)"), errors="coerce"),
                "solicitado_em": solicitado,
                "motivo": _texto_coluna(df, "[Sugerido] Categoria do motivo")
                    .where(_texto_coluna(df, "[Sugerido] Categoria do motivo").ne(""),
                           _texto_coluna(df, "[Cancelamento] - Motivo do cancelamento")),
                "canal": _texto_coluna(df, "[Cancelamento] - Tipo de cancelamento"),
            })
        return pd.DataFrame({
            "cancelamento_id": df["ID"],
            "cliente_id": df["COMPANY_ID"],
            "solicitado_em": data_iso_local(df["DATE_CREATE"]),
            "motivo": df.get("UF_CRM_MOTIVO_CANCELAMENTO"),
            "canal": df.get("SOURCE_ID"),
        })

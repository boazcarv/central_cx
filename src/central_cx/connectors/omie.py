"""Omie (ERP financeiro): contas a receber.

Recursos e chamadas da API (POST JSON com app_key/app_secret):
- clientes        -> /geral/clientes/         call ListarClientes       (lista: clientes_cadastro)
- contas_receber  -> /financas/contareceber/  call ListarContasReceber  (lista: conta_receber_cadastro)

O Omie tem código de cliente próprio. O vínculo com o Bitrix24 fica em
codigo_cliente_integracao, preenchido com o ID da empresa no Bitrix24.

A data em que o título foi pago (data_recebimento) vem das baixas do título. Na integração real
ela deve ser buscada no endpoint de movimentos financeiros e juntada pelo código do lançamento;
confirmar o campo exato na documentação do Omie antes de ligar o modo API.
"""

from __future__ import annotations

from typing import Any

import httpx
import pandas as pd

from .base import Conector, data_br


class OmieApi:
    CHAMADAS = {
        "clientes": ("/geral/clientes/", "ListarClientes", "clientes_cadastro"),
        "contas_receber": ("/financas/contareceber/", "ListarContasReceber", "conta_receber_cadastro"),
    }

    def __init__(self, config: dict[str, Any], cliente: httpx.Client | None = None):
        self.config = config
        self.http = cliente or httpx.Client(timeout=60)

    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        caminho, call, chave_lista = self.CHAMADAS[recurso]
        registros: list[dict[str, Any]] = []
        pagina, total = 1, 1
        while pagina <= total:
            corpo = {"call": call, "app_key": self.config["app_key"], "app_secret": self.config["app_secret"],
                     "param": [{"pagina": pagina, "registros_por_pagina": 500}]}
            r = self.http.post(self.config["base_url"].rstrip("/") + caminho, json=corpo)
            r.raise_for_status()
            dados = r.json()
            total = int(dados.get("total_de_paginas", 1))
            registros.extend({k: "" if v is None else str(v) for k, v in item.items()}
                             for item in dados.get(chave_lista, []))
            pagina += 1
        return registros


class OmieConector(Conector):
    nome = "omie"
    fornece = ("pagamentos",)

    def extrair(self) -> dict[str, pd.DataFrame]:
        clientes = pd.DataFrame(self.transporte.buscar("clientes"))
        contas = pd.DataFrame(self.transporte.buscar("contas_receber"))
        try:
            empresas = pd.DataFrame(self.transporte.buscar("empresas"))
        except (KeyError, AttributeError):
            empresas = pd.DataFrame()
        return {"pagamentos": self._mapear(contas, clientes, empresas)}

    @staticmethod
    def _mapear(contas: pd.DataFrame, clientes: pd.DataFrame, empresas: pd.DataFrame | None = None) -> pd.DataFrame:
        if contas.empty:
            return contas
        oficial = "data_pagamento" in contas.columns
        if oficial:
            codigos_omie = clientes["codigo_cliente_omie"] if "codigo_cliente_omie" in clientes else pd.Series(dtype="object")
            codigos_integracao = clientes["codigo_cliente_integracao"] if "codigo_cliente_integracao" in clientes else pd.Series(dtype="object")
            vinculo = dict(zip(codigos_omie, codigos_integracao))
            if empresas is not None and not empresas.empty and "CNPJ" in empresas.columns:
                cnpj_empresas = empresas["CNPJ"].astype(str).str.replace(r"\D", "", regex=True)
                ids_empresas = pd.to_numeric(empresas["ID"], errors="coerce")
                cnpj_para_cliente = dict(zip(cnpj_empresas, ids_empresas))
                cnpj_clientes = clientes["cnpj_cpf"].astype(str).str.replace(r"\D", "", regex=True) if "cnpj_cpf" in clientes else pd.Series(dtype="object")
                for codigo, cnpj in zip(clientes["codigo_cliente_omie"], cnpj_clientes):
                    vinculo[codigo] = cnpj_para_cliente.get(cnpj)
            cliente_id = contas["codigo_cliente_fornecedor"].map(vinculo)
            return pd.DataFrame({
                "fatura_id": pd.to_numeric(contas["codigo_lancamento_omie"], errors="coerce"),
                "cliente_id": pd.to_numeric(cliente_id, errors="coerce"),
                "emissao": data_br(contas["data_emissao"]),
                "vencimento": data_br(contas["data_vencimento"]),
                "valor": pd.to_numeric(contas["valor_documento"], errors="coerce"),
                "pago_em": data_br(contas["data_pagamento"]),
            })
        vinculo = dict(zip(clientes.get("codigo_cliente_omie", []), clientes.get("codigo_cliente_integracao", [])))
        return pd.DataFrame({
            "fatura_id": contas["codigo_lancamento_omie"],
            "cliente_id": contas["codigo_cliente_fornecedor"].map(vinculo),
            "emissao": data_br(contas["data_emissao"]),
            "vencimento": data_br(contas["data_vencimento"]),
            "valor": pd.to_numeric(contas["valor_documento"], errors="coerce"),
            "pago_em": data_br(contas.get("data_recebimento", pd.Series([""] * len(contas)))),
        })

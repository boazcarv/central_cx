"""Os conectores traduzem cada sistema para o modelo canônico, venha o dado de CSV ou de API."""

from __future__ import annotations

import json

import httpx
import pandas as pd

from central_cx import canonico
from central_cx.connectors.bitrix24 import Bitrix24Api, Bitrix24Conector
from central_cx.connectors.omie import OmieApi, OmieConector
from central_cx.connectors.zabbix import ZabbixApi, ZabbixConector
from central_cx.ingestao import extrair_tudo


def test_csv_vira_modelo_canonico(ambiente):
    tabelas, rel = extrair_tudo(diretorio_csv=ambiente["dados"] / "raw")
    for nome, colunas in canonico.ESQUEMA.items():
        assert list(tabelas[nome].columns) == list(colunas), nome
    assert rel.avisos == []
    assert tabelas["clientes"]["mensalidade"].gt(0).all()
    # Datas do Bitrix24 (ISO com fuso) e do Zabbix (Unix UTC) chegam no horário local
    assert tabelas["chamados"]["aberto_em"].dt.tz is None
    assert tabelas["quedas"]["inicio"].min() >= pd.Timestamp("2025-01-01")


def test_validacao_descarta_orfaos_e_duplicados():
    clientes = pd.DataFrame({"cliente_id": [1], "inicio_contrato": ["2024-01-01"], "mensalidade": [100.0]})
    chamados = pd.DataFrame({"chamado_id": [10, 10, 11], "cliente_id": [1, 1, 999],
                             "aberto_em": ["2025-01-01"] * 3})
    tabelas, rel = canonico.validar({"clientes": clientes, "chamados": chamados})
    assert len(tabelas["chamados"]) == 1
    assert any("duplicadas" in a for a in rel.avisos)
    assert any("cliente desconhecido" in a for a in rel.avisos)


def test_bitrix24_api_pagina_e_mapeia():
    paginas = {
        ("crm.company.list", 0): {"result": [{"ID": "1", "TITLE": "Empresa A", "UF_CRM_EMPRESA_GRUPO": "EVOS",
                                              "UF_CRM_TIPO_CLIENTE": "Privado", "ADDRESS_CITY": "Natal",
                                              "INDUSTRY": "Conectividade", "UF_CRM_PRAZO_MESES": "12",
                                              "UF_CRM_INICIO_CONTRATO": "2023-05-01T00:00:00-03:00",
                                              "UF_CRM_MENSALIDADE": "1500.00|BRL"}], "next": 50},
        ("crm.company.list", 50): {"result": [{"ID": "2", "TITLE": "Empresa B", "UF_CRM_INICIO_CONTRATO":
                                               "2024-01-10T00:00:00-03:00", "UF_CRM_MENSALIDADE": "900|BRL"}]},
        ("crm.item.list", 0): {"result": {"items": [{"id": 7, "companyId": 1, "createdTime":
                                                     "2026-03-02T10:00:00-03:00", "ufCrmFechadoEm": None,
                                                     "ufCrmReaberto": "Y", "ufCrmCategoria": "Lentidão"}]}},
        ("crm.deal.list", 0): {"result": []},
    }
    chamadas = []

    def responder(req: httpx.Request) -> httpx.Response:
        metodo = req.url.path.rsplit("/", 1)[-1].removesuffix(".json")
        corpo = json.loads(req.content)
        chamadas.append((metodo, corpo["start"]))
        return httpx.Response(200, json=paginas[(metodo, corpo["start"])])

    api = Bitrix24Api({"webhook_url": "https://exemplo.bitrix24.com.br/rest/1/abc/", "chamados_entity_type_id": 1036,
                       "cancelamentos_category_id": 4}, httpx.Client(transport=httpx.MockTransport(responder)))
    out = Bitrix24Conector(api).extrair()
    assert ("crm.company.list", 50) in chamadas
    assert out["clientes"]["mensalidade"].tolist() == [1500.0, 900.0]
    assert out["chamados"]["reaberto"].tolist() == [True]
    assert out["chamados"]["fechado_em"].isna().all()


def test_omie_api_usa_vinculo_com_bitrix():
    def responder(req: httpx.Request) -> httpx.Response:
        corpo = json.loads(req.content)
        assert corpo["app_key"] == "k" and corpo["param"][0]["registros_por_pagina"] == 500
        if corpo["call"] == "ListarClientes":
            return httpx.Response(200, json={"total_de_paginas": 1, "clientes_cadastro": [
                {"codigo_cliente_omie": 555, "codigo_cliente_integracao": "1001"}]})
        pagina = corpo["param"][0]["pagina"]
        return httpx.Response(200, json={"total_de_paginas": 2, "conta_receber_cadastro": [
            {"codigo_lancamento_omie": 900 + pagina, "codigo_cliente_fornecedor": 555, "data_emissao": "01/03/2026",
             "data_vencimento": "10/03/2026", "valor_documento": 120.5, "data_recebimento": None}]})

    api = OmieApi({"base_url": "https://app.omie.com.br/api/v1", "app_key": "k", "app_secret": "s"},
                  httpx.Client(transport=httpx.MockTransport(responder)))
    pg = OmieConector(api).extrair()["pagamentos"]
    assert len(pg) == 2
    assert pg["cliente_id"].tolist() == ["1001", "1001"]
    assert pg["vencimento"].iloc[0] == pd.Timestamp("2026-03-10")


def test_zabbix_api_tags_e_recuperacao():
    def responder(req: httpx.Request) -> httpx.Response:
        assert req.headers["Authorization"] == "Bearer tk"
        corpo = json.loads(req.content)
        if corpo["method"] == "host.get":
            res = [{"hostid": "10", "host": "evos-c1-p01", "name": "Sede",
                    "tags": [{"tag": "cliente", "value": "1"}, {"tag": "tipo", "value": "Link dedicado"}]}]
        elif "eventids" in corpo["params"]:
            res = [{"eventid": "501", "clock": "1767268800"}]
        else:
            res = [{"eventid": "500", "name": "Link down em evos-c1-p01", "severity": "5", "clock": "1767265200",
                    "r_eventid": "501", "hosts": [{"hostid": "10"}]},
                   {"eventid": "502", "name": "Latência alta em evos-c1-p01", "severity": "3",
                    "clock": "1767265200", "r_eventid": "0", "hosts": [{"hostid": "10"}]}]
        return httpx.Response(200, json={"jsonrpc": "2.0", "result": res, "id": corpo["id"]})

    api = ZabbixApi({"url": "https://zabbix.exemplo", "token": "tk"},
                    httpx.Client(transport=httpx.MockTransport(responder)))
    out = ZabbixConector(api).extrair()
    q = out["quedas"].set_index("evento_id")
    assert out["pontos"]["cliente_id"].tolist() == ["1"]
    assert q.loc["500", "tipo"] == "Queda" and q.loc["502", "tipo"] == "Instabilidade"
    assert (q.loc["500", "fim"] - q.loc["500", "inicio"]) == pd.Timedelta(hours=1)
    assert pd.isna(q.loc["502", "fim"])  # problema ainda aberto

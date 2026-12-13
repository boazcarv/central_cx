"""Zabbix (monitoramento): pontos do cliente e quedas/instabilidades.

Recursos e métodos JSON-RPC (POST <url>/api_jsonrpc.php, token no cabeçalho Authorization):
- hosts      -> host.get  com selectTags; a tag "cliente" guarda o ID da empresa no Bitrix24
- problemas  -> event.get (source=0, object=0, value=1) e, para a hora de recuperação,
                event.get dos r_eventid

Severidade do Zabbix: 3 = Média, 4 = Alta, 5 = Desastre.
"""

from __future__ import annotations

import time
from typing import Any

import httpx
import pandas as pd

from .base import Conector, data_unix_local

SEVERIDADE = {"0": "Não classificada", "1": "Informação", "2": "Atenção", "3": "Média", "4": "Alta", "5": "Desastre"}
PALAVRAS_QUEDA = ("down", "offline", "indisponível", "indisponivel", "unreachable")


class ZabbixApi:
    def __init__(self, config: dict[str, Any], cliente: httpx.Client | None = None):
        self.config = config
        self.endpoint = config["url"].rstrip("/") + "/api_jsonrpc.php"
        self.http = cliente or httpx.Client(timeout=60)
        self._id = 0

    def _rpc(self, metodo: str, params: dict[str, Any]) -> Any:
        self._id += 1
        r = self.http.post(self.endpoint, json={"jsonrpc": "2.0", "method": metodo, "params": params, "id": self._id},
                           headers={"Authorization": f"Bearer {self.config['token']}"})
        r.raise_for_status()
        dados = r.json()
        if "error" in dados:
            raise RuntimeError(f"Zabbix {metodo}: {dados['error']}")
        return dados["result"]

    def buscar(self, recurso: str) -> list[dict[str, Any]]:
        if recurso == "hosts":
            hosts = self._rpc("host.get", {"output": ["hostid", "host", "name"], "selectTags": "extend"})
            saida = []
            for h in hosts:
                linha = {"hostid": h["hostid"], "host": h["host"], "name": h["name"]}
                for t in h.get("tags", []):
                    linha[f"tag_{t['tag']}"] = t["value"]
                saida.append(linha)
            return saida
        if recurso == "problemas":
            desde = int(time.time()) - int(self.config.get("dias_historico", 455)) * 86400
            eventos = self._rpc("event.get", {
                "output": ["eventid", "name", "severity", "clock", "r_eventid"], "source": 0, "object": 0,
                "value": 1, "time_from": desde, "selectHosts": ["hostid"], "sortfield": ["clock"]})
            r_ids = [e["r_eventid"] for e in eventos if e.get("r_eventid") not in (None, "0")]
            recuperacao = {}
            if r_ids:
                for r in self._rpc("event.get", {"output": ["eventid", "clock"], "eventids": r_ids}):
                    recuperacao[r["eventid"]] = r["clock"]
            return [{"eventid": e["eventid"], "hostid": (e.get("hosts") or [{}])[0].get("hostid", ""),
                     "name": e["name"], "severity": e["severity"], "clock": e["clock"],
                     "r_clock": recuperacao.get(e.get("r_eventid"), "0")} for e in eventos]
        raise KeyError(recurso)


class ZabbixConector(Conector):
    nome = "zabbix"
    fornece = ("pontos", "quedas")

    def extrair(self) -> dict[str, pd.DataFrame]:
        try:
            pontos_raw = pd.DataFrame(self.transporte.buscar("pontos"))
        except (KeyError, AttributeError):
            pontos_raw = pd.DataFrame()
        try:
            eventos = pd.DataFrame(self.transporte.buscar("eventos"))
        except (KeyError, AttributeError):
            eventos = pd.DataFrame()
        if not pontos_raw.empty and not eventos.empty:
            pontos = self._mapear_pontos_oficiais(pontos_raw)
            return {"pontos": pontos, "quedas": self._mapear_eventos_oficiais(eventos, pontos)}
        hosts = pd.DataFrame(self.transporte.buscar("hosts"))
        problemas = pd.DataFrame(self.transporte.buscar("problemas"))
        pontos = self._mapear_hosts(hosts)
        return {"pontos": pontos, "quedas": self._mapear_problemas(problemas, pontos)}

    @staticmethod
    def _mapear_pontos_oficiais(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        if "ID" not in df.columns:
            return pd.DataFrame()
        return pd.DataFrame({
            "ponto_id": pd.to_numeric(df["ID"], errors="coerce"),
            "cliente_id": pd.to_numeric(df["Cliente (ID da empresa)"], errors="coerce"),
            "nome": df["Nome do Ponto"],
            "tipo": df.get("Tipo de Contrato"),
            "host": df["Etiqueta"],
        })

    @staticmethod
    def _mapear_eventos_oficiais(df: pd.DataFrame, pontos: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        problemas = df[pd.to_numeric(df["value"], errors="coerce").eq(1)].copy()
        if problemas.empty:
            return pd.DataFrame(columns=["evento_id", "ponto_id", "cliente_id", "descricao",
                                         "tipo", "severidade", "inicio", "fim"])
        recuperacoes = df[pd.to_numeric(df["value"], errors="coerce").eq(0)].copy()
        recuperacao_relogio = {}
        if not recuperacoes.empty:
            recuperacao_relogio = dict(zip(
                pd.to_numeric(recuperacoes["eventid"], errors="coerce"),
                pd.to_numeric(recuperacoes["clock"], errors="coerce"),
            ))
        etiquetas = pontos.set_index("host")
        problema_etiqueta = problemas["tag_CODIGO_INTEGRACAO_PONTO_ACESSO"].astype(str)
        ponto_ids = problema_etiqueta.map(etiquetas["ponto_id"].astype(str).to_dict())
        cliente_ids = problema_etiqueta.map(etiquetas["cliente_id"].astype(str).to_dict())
        r_ids = pd.to_numeric(problemas["r_eventid"], errors="coerce")
        r_clock = r_ids.map(recuperacao_relogio).fillna(0)
        nome = problemas["name"].astype(str)
        queda = nome.str.lower().str.contains("|".join(PALAVRAS_QUEDA), regex=True)
        severidade = pd.to_numeric(problemas["severity"], errors="coerce").astype("Int64").astype(str).replace(
            {"0": "Não classificada", "2": "Atenção", "3": "Média", "4": "Alta", "5": "Desastre"})
        return pd.DataFrame({
            "evento_id": pd.to_numeric(problemas["eventid"], errors="coerce"),
            "ponto_id": pd.to_numeric(ponto_ids, errors="coerce"),
            "cliente_id": pd.to_numeric(cliente_ids, errors="coerce"),
            "descricao": problemas["name"],
            "tipo": queda.map({True: "Queda", False: "Instabilidade"}),
            "severidade": severidade,
            "inicio": data_unix_local(problemas["clock"]),
            "fim": data_unix_local(r_clock),
        })

    @staticmethod
    def _mapear_hosts(df: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        return pd.DataFrame({
            "ponto_id": df["hostid"], "cliente_id": df["tag_cliente"], "nome": df["name"],
            "tipo": df.get("tag_tipo"), "host": df["host"],
        })

    @staticmethod
    def _mapear_problemas(df: pd.DataFrame, pontos: pd.DataFrame) -> pd.DataFrame:
        if df.empty:
            return df
        cliente_do_host = dict(zip(pontos["ponto_id"].astype(str), pontos["cliente_id"]))
        nome = df["name"].str.lower()
        queda = nome.str.contains("|".join(PALAVRAS_QUEDA))
        return pd.DataFrame({
            "evento_id": df["eventid"], "ponto_id": df["hostid"],
            "cliente_id": df["hostid"].astype(str).map(cliente_do_host),
            "descricao": df["name"], "tipo": queda.map({True: "Queda", False: "Instabilidade"}),
            "severidade": df["severity"].astype(str).map(SEVERIDADE),
            "inicio": data_unix_local(df["clock"]), "fim": data_unix_local(df["r_clock"]),
        })

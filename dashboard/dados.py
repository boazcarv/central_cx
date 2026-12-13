"""Acesso aos dados do painel.

Com CX_API_URL definido, o painel consome a API REST (arquitetura de produção).
Sem ele, usa a mesma camada de serviço da API diretamente (modo protótipo, sem subir a API).
"""

from __future__ import annotations

import os
from typing import Any

API = os.environ.get("CX_API_URL", "").rstrip("/")

if API:
    import httpx

    _http = httpx.Client(base_url=API, timeout=30)

    def _get(caminho: str, **params: Any) -> Any:
        r = _http.get(caminho, params={k: v for k, v in params.items() if v is not None})
        r.raise_for_status()
        return r.json()

    def resumo() -> dict: return _get("/resumo")
    def metadados() -> dict: return _get("/modelo")["metadados"]
    def metricas() -> dict: return _get("/metricas")
    def modelo() -> dict: return _get("/modelo")
    def listar_clientes(**filtros: Any) -> list[dict]: return _get("/clientes", limite=1000, **filtros)
    def cliente(cid: int) -> dict: return _get(f"/clientes/{cid}")
    def linha_do_tempo(cid: int, semanas: int = 26) -> dict: return _get(f"/clientes/{cid}/linha-do-tempo",
                                                                        semanas=semanas)

    def registrar_acao(cid: int, acao: str, responsavel: str | None, status: str, observacao: str | None) -> dict:
        r = _http.post(f"/clientes/{cid}/acoes", json={"acao": acao, "responsavel": responsavel,
                                                        "status": status, "observacao": observacao})
        r.raise_for_status()
        return r.json()
else:
    from central_cx import servico as _s

    resumo, metadados, metricas, modelo = _s.resumo, _s.metadados, _s.metricas, _s.modelo
    cliente, linha_do_tempo, registrar_acao = _s.cliente, _s.linha_do_tempo, _s.registrar_acao

    def listar_clientes(**filtros: Any) -> list[dict]:
        return _s.listar_clientes(limite=1000, **filtros)

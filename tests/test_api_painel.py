"""API e painel funcionando em cima do banco gerado pelo pipeline."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "dashboard" / "app.py")


def test_api_fluxo_completo(ambiente):
    from central_cx.api import app

    c = TestClient(app)
    assert c.get("/saude").json()["status"] == "ok"
    r = c.get("/resumo").json()
    assert sum(r["por_faixa"].values()) == r["clientes_ativos"]

    lista = c.get("/clientes", params={"faixa": "Alto"}).json()
    assert lista and all(x["faixa"] == "Alto" for x in lista)
    assert lista == sorted(lista, key=lambda x: -x["nota"])

    cid = lista[0]["cliente_id"]
    risco = c.get(f"/clientes/{cid}/risco").json()
    assert risco["acao"] and risco["fatores"] and risco["evolucao"]
    lt = c.get(f"/clientes/{cid}/linha-do-tempo", params={"semanas": 12}).json()
    assert len(lt["semanas"]) >= 12

    novo = c.post(f"/clientes/{cid}/acoes", json={"acao": "Ligação ao cliente", "status": "Concluída"})
    assert novo.status_code == 201
    assert c.get(f"/clientes/{cid}/acoes").json()[0]["acao"] == "Ligação ao cliente"

    assert c.get("/clientes/1").status_code == 404
    assert c.get("/clientes", params={"faixa": "Altíssimo"}).status_code == 422
    assert "abordagens" in c.get("/metricas").json()


def test_painel_abre_as_tres_paginas(ambiente):
    for pagina in ["Clientes em risco", "Ficha do cliente", "Como a nota funciona"]:
        at = AppTest.from_file(APP, default_timeout=60)
        at.session_state["pagina"] = pagina
        at.run()
        assert not at.exception, (pagina, [e.value for e in at.exception])
        assert at.title

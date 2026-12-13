"""API REST da Central. Documentação interativa em /docs.

Uso:  uvicorn central_cx.api:app --reload
"""

from __future__ import annotations

from typing import Literal

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import __version__, servico

app = FastAPI(
    title="Central Inteligente de Experiência do Cliente",
    version=__version__,
    description="Nota de risco de cancelamento por cliente, com motivo e ação sugerida. "
                "Dados fictícios (LGPD).",
)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

Faixa = Literal["Alto", "Médio", "Baixo"]
Motivo = Literal["Técnico", "Atendimento", "Financeiro", "Relacionamento"]


class AcaoEntrada(BaseModel):
    acao: str = Field(..., min_length=3, examples=["Revisão técnica proativa dos pontos com mais quedas"])
    responsavel: str | None = Field(None, examples=["Suporte N2"])
    status: Literal["Planejada", "Em andamento", "Concluída", "Sem sucesso"] = "Planejada"
    observacao: str | None = None


def _cliente_ou_404(cliente_id: int) -> dict:
    c = servico.cliente(cliente_id)
    if c is None:
        raise HTTPException(404, f"Cliente {cliente_id} não encontrado")
    return c


@app.get("/saude", tags=["Sistema"])
def saude() -> dict:
    meta = servico.metadados()
    return {"status": "ok", "versao": __version__, "data_ref": meta["data_ref"], "fonte": meta["fonte"]}


@app.get("/resumo", tags=["Painel"])
def resumo() -> dict:
    return servico.resumo()


@app.get("/clientes", tags=["Clientes"])
def clientes(faixa: Faixa | None = None, motivo: Motivo | None = None, empresa: str | None = None,
             tipo: Literal["Público", "Privado"] | None = None, busca: str | None = None,
             limite: int = Query(100, ge=1, le=1000)) -> list[dict]:
    """Clientes ativos ordenados pela nota de risco (maior primeiro)."""
    return servico.listar_clientes(faixa, motivo, empresa, tipo, busca, limite)


@app.get("/clientes/{cliente_id}", tags=["Clientes"])
def detalhe(cliente_id: int) -> dict:
    return _cliente_ou_404(cliente_id)


@app.get("/clientes/{cliente_id}/risco", tags=["Clientes"])
def risco(cliente_id: int) -> dict:
    """Nota, faixa, motivo principal, fatores que mais pesaram e ação sugerida."""
    c = _cliente_ou_404(cliente_id)
    if c["risco"] is None:
        raise HTTPException(404, f"Cliente {cliente_id} não está ativo na data de referência")
    return {"cliente_id": cliente_id, "nome": c["cadastro"]["nome"], **c["risco"], "evolucao": c["evolucao"]}


@app.get("/clientes/{cliente_id}/linha-do-tempo", tags=["Clientes"])
def linha_do_tempo(cliente_id: int, semanas: int = Query(26, ge=4, le=104)) -> dict:
    _cliente_ou_404(cliente_id)
    return servico.linha_do_tempo(cliente_id, semanas)


@app.get("/clientes/{cliente_id}/acoes", tags=["Ações"])
def acoes(cliente_id: int) -> list[dict]:
    _cliente_ou_404(cliente_id)
    return servico.listar_acoes(cliente_id)


@app.post("/clientes/{cliente_id}/acoes", status_code=201, tags=["Ações"])
def registrar(cliente_id: int, entrada: AcaoEntrada) -> dict:
    """Registra o que o time fez. Em produção, isto também cria a tarefa no Bitrix24."""
    _cliente_ou_404(cliente_id)
    return servico.registrar_acao(cliente_id, entrada.acao, entrada.responsavel, entrada.status, entrada.observacao)


@app.get("/metricas", tags=["Modelo"])
def metricas() -> dict:
    """Resultado do backtest no tempo e da validação cega."""
    return servico.metricas()


@app.get("/modelo", tags=["Modelo"])
def modelo() -> dict:
    """Regras calibradas e coeficientes do modelo, para auditoria."""
    return {**servico.modelo(), "metadados": servico.metadados()}

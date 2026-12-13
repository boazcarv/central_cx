"""Consultas usadas pela API e pelo painel. Uma camada só, para os dois mostrarem a mesma coisa."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from . import armazenamento
from .config import caminho_banco, caminho_dados

JSON_COLS = ["pontos_por_categoria", "fatores", "protecoes", "passos", "reforcos"]


def _banco() -> Path:
    return caminho_banco()


def _limpar(registros: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Converte JSON gravado como texto, datas e NaN para tipos que viram JSON."""
    out = []
    for r in registros:
        novo = {}
        for k, v in r.items():
            if k in JSON_COLS and isinstance(v, str):
                v = json.loads(v)
            elif isinstance(v, pd.Timestamp):
                v = v.isoformat()
            elif isinstance(v, float) and pd.isna(v):
                v = None
            elif v is pd.NA or v is pd.NaT:
                v = None
            elif hasattr(v, "item"):
                v = v.item()
            novo[k] = v
        out.append(novo)
    return out


def metadados() -> dict[str, Any]:
    return armazenamento.documento(_banco(), "metadados")


def metricas() -> dict[str, Any]:
    return armazenamento.documento(_banco(), "metricas")


def modelo() -> dict[str, Any]:
    b = _banco()
    return {"regras": _limpar(armazenamento.consultar(b, "SELECT * FROM regras_calibradas").to_dict("records")),
            "coeficientes": _limpar(armazenamento.consultar(b, "SELECT * FROM coeficientes ORDER BY abs(coeficiente) DESC")
                                    .to_dict("records"))}


def resumo() -> dict[str, Any]:
    df = armazenamento.consultar(_banco(), """
        SELECT n.faixa, n.motivo_principal, c.mensalidade, c.empresa_grupo, c.tipo
        FROM notas_atuais n JOIN clientes c USING (cliente_id)""")
    risco = df[df["faixa"].isin(["Alto", "Médio"])]
    meta = metadados()
    return {
        "data_ref": meta["data_ref"],
        "clientes_ativos": len(df),
        "por_faixa": {f: int((df["faixa"] == f).sum()) for f in ["Alto", "Médio", "Baixo"]},
        "receita_mensal_em_risco": {f: round(float(df.loc[df["faixa"] == f, "mensalidade"].sum()), 2)
                                    for f in ["Alto", "Médio"]},
        "receita_mensal_total": round(float(df["mensalidade"].sum()), 2),
        "motivos_em_risco": risco["motivo_principal"].value_counts().to_dict(),
        "alto_por_empresa": df[df["faixa"] == "Alto"]["empresa_grupo"].value_counts().to_dict(),
    }


def listar_clientes(faixa: str | None = None, motivo: str | None = None, empresa: str | None = None,
                    tipo: str | None = None, busca: str | None = None, limite: int = 500) -> list[dict[str, Any]]:
    filtros, params = [], []
    for col, val in [("n.faixa", faixa), ("n.motivo_principal", motivo), ("c.empresa_grupo", empresa), ("c.tipo", tipo)]:
        if val:
            filtros.append(f"{col} = ?")
            params.append(val)
    if busca:
        filtros.append("(lower(c.nome) LIKE ? OR CAST(c.cliente_id AS VARCHAR) = ?)")
        params += [f"%{busca.lower()}%", busca]
    where = ("WHERE " + " AND ".join(filtros)) if filtros else ""
    meta = metadados()
    df = armazenamento.consultar(_banco(), f"""
        WITH anterior AS (
            SELECT cliente_id, nota AS nota_anterior FROM evolucao_notas
            WHERE data_ref = (SELECT max(data_ref) FROM evolucao_notas WHERE data_ref < ?::TIMESTAMP)
        )
        SELECT c.cliente_id, c.nome, c.empresa_grupo, c.tipo, c.cidade, c.mensalidade,
               n.nota, n.faixa, n.motivo_principal, n.acao, n.responsavel, n.prazo_horas, n.fatores,
               a.nota_anterior
        FROM notas_atuais n JOIN clientes c USING (cliente_id) LEFT JOIN anterior a USING (cliente_id)
        {where}
        ORDER BY n.nota DESC LIMIT {int(limite)}""", [meta["data_ref"], *params])
    regs = _limpar(df.to_dict("records"))
    for r in regs:
        fatores = r.pop("fatores") or []
        do_motivo = [f for f in fatores if f["categoria"] == r["motivo_principal"]] or fatores
        r["principal_sinal"] = do_motivo[0]["texto"] if do_motivo else None
        r["variacao_nota"] = round(r["nota"] - r["nota_anterior"], 1) if r.get("nota_anterior") is not None else None
    return regs


def cliente(cliente_id: int) -> dict[str, Any] | None:
    b = _banco()
    cad = armazenamento.consultar(b, "SELECT * FROM clientes WHERE cliente_id = ?", [cliente_id])
    if cad.empty:
        return None
    nota = armazenamento.consultar(b, "SELECT * FROM notas_atuais WHERE cliente_id = ?", [cliente_id])
    feats = armazenamento.consultar(b, "SELECT * FROM features_atuais WHERE cliente_id = ?", [cliente_id])
    evol = armazenamento.consultar(b, "SELECT data_ref, nota, faixa FROM evolucao_notas WHERE cliente_id = ? "
                                      "ORDER BY data_ref", [cliente_id])
    canc = armazenamento.consultar(b, "SELECT solicitado_em, motivo FROM cancelamentos WHERE cliente_id = ?",
                                   [cliente_id])
    pontos = armazenamento.consultar(b, "SELECT ponto_id, nome, tipo, host FROM pontos WHERE cliente_id = ? "
                                        "ORDER BY ponto_id", [cliente_id])
    return {
        "cadastro": _limpar(cad.to_dict("records"))[0],
        "risco": _limpar(nota.to_dict("records"))[0] if len(nota) else None,
        "sinais": _limpar(feats.to_dict("records"))[0] if len(feats) else None,
        "evolucao": _limpar(evol.to_dict("records")),
        "cancelamento": _limpar(canc.to_dict("records"))[0] if len(canc) else None,
        "pontos": _limpar(pontos.to_dict("records")),
        "acoes_registradas": listar_acoes(cliente_id),
    }


def linha_do_tempo(cliente_id: int, semanas: int = 26) -> dict[str, Any]:
    b = _banco()
    fim = pd.Timestamp(metadados()["data_ref"])
    ini = fim - pd.Timedelta(weeks=semanas)
    q = armazenamento.consultar(b, "SELECT inicio, fim, tipo, descricao, severidade FROM quedas "
                                   "WHERE cliente_id = ? AND inicio >= ? ORDER BY inicio", [cliente_id, ini])
    ch = armazenamento.consultar(b, "SELECT aberto_em, fechado_em, categoria, reaberto, csat FROM chamados "
                                    "WHERE cliente_id = ? AND aberto_em >= ? ORDER BY aberto_em", [cliente_id, ini])
    pg = armazenamento.consultar(b, "SELECT vencimento, pago_em, valor FROM pagamentos "
                                    "WHERE cliente_id = ? AND vencimento >= ? AND vencimento < ? ORDER BY vencimento",
                                 [cliente_id, ini, fim])
    sem = pd.date_range(ini, fim, freq="W-MON")
    q["semana"] = q["inicio"].dt.to_period("W-SUN").dt.start_time
    q["minutos"] = ((q["fim"].fillna(fim) - q["inicio"]).dt.total_seconds() / 60).clip(lower=0)
    ch["semana"] = ch["aberto_em"].dt.to_period("W-SUN").dt.start_time
    por_semana = pd.DataFrame(index=sem)
    por_semana["quedas"] = q[q["tipo"] == "Queda"].groupby("semana").size()
    por_semana["instabilidades"] = q[q["tipo"] != "Queda"].groupby("semana").size()
    por_semana["minutos_fora"] = q[q["tipo"] == "Queda"].groupby("semana")["minutos"].sum().round(0)
    por_semana["chamados"] = ch.groupby("semana").size()
    por_semana = por_semana.fillna(0).reset_index(names="semana")
    pg["atraso_dias"] = ((pg["pago_em"].fillna(fim) - pg["vencimento"]).dt.days).clip(lower=0)
    pg["situacao"] = pg["pago_em"].map(lambda v: "Paga" if pd.notna(v) else "Em aberto")
    return {
        "semanas": _limpar(por_semana.to_dict("records")),
        "faturas": _limpar(pg.to_dict("records")),
        "ultimos_eventos": _limpar(
            pd.concat([
                q.assign(quando=q["inicio"], origem="Zabbix",
                         texto=q["tipo"] + ": " + q["descricao"] + " (" + q["minutos"].round(0).astype(int).astype(str) + " min)"),
                ch.assign(quando=ch["aberto_em"], origem="Bitrix24",
                          texto="Chamado: " + ch["categoria"] + ch["reaberto"].map(lambda r: " (reaberto)" if r else "")),
                pg[pg["atraso_dias"] > 5].assign(quando=pg["vencimento"], origem="Omie",
                                                 texto="Fatura " + pg["situacao"].str.lower() + " com "
                                                 + pg["atraso_dias"].astype(int).astype(str) + " dias de atraso"),
            ])[["quando", "origem", "texto"]].sort_values("quando", ascending=False).head(15).to_dict("records")),
    }


# ---- Ações registradas pelo time (SQLite separado: o banco analítico fica só leitura) ----

def _acoes_db() -> sqlite3.Connection:
    caminho = caminho_dados("acoes.sqlite")
    caminho.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(caminho)
    con.execute("""CREATE TABLE IF NOT EXISTS acoes (
        id INTEGER PRIMARY KEY AUTOINCREMENT, cliente_id INTEGER NOT NULL, acao TEXT NOT NULL,
        responsavel TEXT, status TEXT NOT NULL, observacao TEXT, registrado_em TEXT NOT NULL)""")
    return con


def registrar_acao(cliente_id: int, acao: str, responsavel: str | None, status: str,
                   observacao: str | None = None) -> dict[str, Any]:
    agora = datetime.now().isoformat(timespec="seconds")
    with _acoes_db() as con:
        cur = con.execute("INSERT INTO acoes (cliente_id, acao, responsavel, status, observacao, registrado_em) "
                          "VALUES (?, ?, ?, ?, ?, ?)", (cliente_id, acao, responsavel, status, observacao, agora))
        novo = cur.lastrowid
    return {"id": novo, "cliente_id": cliente_id, "acao": acao, "responsavel": responsavel, "status": status,
            "observacao": observacao, "registrado_em": agora}


def listar_acoes(cliente_id: int) -> list[dict[str, Any]]:
    with _acoes_db() as con:
        con.row_factory = sqlite3.Row
        return [dict(r) for r in con.execute("SELECT * FROM acoes WHERE cliente_id = ? ORDER BY id DESC",
                                             (cliente_id,))]

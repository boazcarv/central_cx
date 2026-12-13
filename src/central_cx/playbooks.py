"""Escolhe a ação sugerida para cada cliente a partir de config/playbooks.yaml."""

from __future__ import annotations

from typing import Any

import pandas as pd


def _combina(quando: dict[str, Any], ctx: dict[str, Any]) -> bool:
    for chave, esperado in quando.items():
        if chave == "mensalidade_percentil_min":
            if ctx["mensalidade_percentil"] < esperado:
                return False
        elif ctx.get(chave) != esperado:
            return False
    return True


def sugerir(notas: pd.DataFrame, clientes: pd.DataFrame, config: dict) -> pd.DataFrame:
    cli = clientes.set_index(clientes["cliente_id"].astype(int))
    percentil = cli["mensalidade"].rank(pct=True) * 100
    acoes = []
    for _, n in notas.iterrows():
        cid = int(n["cliente_id"])
        ctx = {"motivo": n["motivo_principal"], "faixa": n["faixa"], "tipo": cli.at[cid, "tipo"],
               "mensalidade_percentil": float(percentil.get(cid, 0))}
        if n["faixa"] == "Baixo":
            ctx["motivo"] = None  # cliente sem risco relevante cai no acompanhamento de rotina
        pb = next(p for p in config["playbooks"] if _combina(p.get("quando", {}), ctx))
        extras = [e["acao"] for e in config.get("escalonamento", []) if _combina(e["quando"], ctx)]
        acoes.append({"cliente_id": cid, "acao": pb["acao"], "responsavel": pb["responsavel"],
                      "prazo_horas": int(pb["prazo_horas"]), "passos": pb.get("passos", []), "reforcos": extras})
    return pd.DataFrame(acoes)

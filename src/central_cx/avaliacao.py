"""Validação: a nota acerta quem cancela? O motivo apontado bate com o motivo real?

Backtest no tempo: treina com fotos antigas e testa nos meses seguintes, como seria na vida real.
Os números vêm sempre com as contagens, porque a base é pequena e porcentagens enganam.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

from .canonico import categoria_motivo


def _auc(y: pd.Series, s: pd.Series) -> float | None:
    return round(float(roc_auc_score(y, s)), 3) if y.nunique() == 2 else None


def avaliar(notas: pd.DataFrame, fotos: pd.DataFrame, mapa_motivos: dict, fracao_lista: float = 0.05
            ) -> dict[str, Any]:
    """notas e fotos alinhadas linha a linha (mesma ordem), com várias datas de referência."""
    d = notas.copy()
    d["data_ref"] = fotos["data_ref"].to_numpy()
    d["cancelou"] = fotos["cancelou"].to_numpy()
    d["motivo_real"] = fotos["motivo_real"].to_numpy()
    base = float(d["cancelou"].mean())

    abordagens = {}
    for nome, col in [("Só regras", "nota_regras"), ("Só modelo", "nota_modelo"), ("Híbrido", "nota")]:
        acertos, cancel, ks = 0, 0, []
        for _, g in d.groupby("data_ref"):
            k = max(1, int(round(len(g) * fracao_lista)))
            ks.append(k)
            acertos += int(g.nlargest(k, col)["cancelou"].sum())
            cancel += int(g["cancelou"].sum())
        lista_total = sum(ks)
        abordagens[nome] = {
            "auc": _auc(d["cancelou"], d[col]),
            "lista_por_mes": int(round(np.mean(ks))),
            "acertos_na_lista": acertos, "tamanho_lista_total": lista_total, "cancelamentos": cancel,
            "precisao_lista": round(acertos / lista_total, 3) if lista_total else None,
            "cobertura": round(acertos / cancel, 3) if cancel else None,
            "lift": round((acertos / lista_total) / base, 1) if lista_total and base else None,
        }

    faixas = {}
    meses = d["data_ref"].nunique()
    for f in ["Alto", "Médio", "Baixo"]:
        g = d[d["faixa"] == f]
        faixas[f] = {"clientes_por_mes": round(len(g) / meses, 1), "cancelaram": int(g["cancelou"].sum()),
                     "taxa": round(float(g["cancelou"].mean()), 3) if len(g) else None}

    # Motivo: entre quem cancelou e estava em Alto/Médio, o motivo apontado bate com o declarado?
    c = d[(d["cancelou"] == 1) & d["faixa"].isin(["Alto", "Médio"])].copy()
    c["categoria_real"] = c["motivo_real"].map(lambda m: categoria_motivo(m, mapa_motivos))
    explicaveis = c[c["categoria_real"] != "Outros"]
    motivo = {
        "avaliados": len(explicaveis),
        "acertos": int((explicaveis["categoria_real"] == explicaveis["motivo_principal"]).sum()),
        "fora_do_alcance": int((c["categoria_real"] == "Outros").sum()),
        "exemplos": explicaveis[["cliente_id", "data_ref", "motivo_principal", "categoria_real", "motivo_real"]]
        .assign(data_ref=lambda x: x["data_ref"].astype(str)).head(12).to_dict("records"),
    }
    motivo["taxa_acerto"] = round(motivo["acertos"] / motivo["avaliados"], 3) if motivo["avaliados"] else None

    return {
        "periodo": [str(d["data_ref"].min().date()), str(d["data_ref"].max().date())],
        "meses": meses, "clientes_mes": int(round(len(d) / meses)), "taxa_base": round(base, 4),
        "abordagens": abordagens, "faixas": faixas, "motivo": motivo,
    }


def validacao_cega(notas: pd.DataFrame, gabarito: pd.DataFrame | None, fracao_lista: float = 0.05
                   ) -> dict[str, Any] | None:
    """Compara a nota de hoje com cancelamentos que só acontecem depois do corte da base."""
    if gabarito is None or gabarito.empty:
        return None
    ids = set(gabarito["cliente_id"].astype(int))
    k = max(1, int(round(len(notas) * fracao_lista)))
    top = notas.nlargest(k, "nota")
    em_risco = notas[notas["faixa"].isin(["Alto", "Médio"])]
    pos = notas.sort_values("nota", ascending=False).reset_index(drop=True)
    posicoes = {int(r.cliente_id): i + 1 for i, r in pos.iterrows() if int(r.cliente_id) in ids}
    return {
        "cancelamentos_futuros": len(ids & set(notas["cliente_id"].astype(int))),
        "lista": k, "acertos_na_lista": int(top["cliente_id"].isin(ids).sum()),
        "em_alto_ou_medio": int(em_risco["cliente_id"].isin(ids).sum()),
        "clientes_alto_ou_medio": len(em_risco),
        "posicoes_no_ranking": sorted(posicoes.values()),
        "total_clientes": len(notas),
    }

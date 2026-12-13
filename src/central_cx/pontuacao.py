"""Junta regras e modelo numa nota única, explica o porquê e escolhe a ação.

Nota = peso_regras × nota_regras + peso_modelo × nota_modelo   (0 a 100)

Explicação: cada variável recebe uma parte da nota.
- Da parte das regras, recebe os pontos da sua regra.
- Da parte do modelo, recebe uma fatia proporcional à sua contribuição positiva.
A soma das partes é a própria nota, então "o que mais pesou" fica fácil de mostrar.
"""

from __future__ import annotations

import re
from typing import Any

import numpy as np
import pandas as pd

from .features import CATEGORIA_FEATURE
from .modelo import ModeloRisco
from .regras import Regra, pontuar as pontuar_regras

CATEGORIAS = ["Técnico", "Atendimento", "Financeiro", "Relacionamento"]
_NUMERO = re.compile(r"\d+(?:,\d{3})*(?:\.\d+)?")
_TROCA = str.maketrans({",": ".", ".": ","})


def faixa(nota: float, faixas: dict[str, float]) -> str:
    if nota >= faixas["Alto"]:
        return "Alto"
    if nota >= faixas["Médio"]:
        return "Médio"
    return "Baixo"


def _texto(modelo_txt: str | None, linha: dict[str, Any], padrao: str) -> str:
    if not modelo_txt:
        return padrao
    try:
        texto = modelo_txt.format(**linha)
    except (KeyError, ValueError, TypeError):
        return padrao
    # Números no padrão brasileiro: 1,234.5 -> 1.234,5 (só dentro dos números)
    return _NUMERO.sub(lambda m: m.group(0).translate(_TROCA), texto)


def decompor(f: pd.DataFrame, regras: list[Regra], modelo: ModeloRisco, cfg: dict
             ) -> tuple[pd.Series, pd.Series, pd.Series, pd.DataFrame, pd.DataFrame]:
    """Nota final, nota das regras, nota do modelo, parte de cada variável e contribuições do modelo.
    A soma das partes de cada linha é igual à nota final."""
    f = f.reset_index(drop=True)
    w_r, w_m = cfg["pesos_nota"]["regras"], cfg["pesos_nota"]["modelo"]
    nota_r, pts_r = pontuar_regras(regras, f)
    prob = modelo.probabilidade(f)
    nota_m = prob * 100
    contrib = modelo.contribuicoes(f)
    positivas = contrib.drop(columns=[c for c in modelo.controles if c in contrib]).clip(lower=0)
    fatia = positivas.div(positivas.sum(axis=1).replace(0, np.nan), axis=0).fillna(0)

    todas = sorted(set(pts_r.columns) | set(contrib.columns))
    partes = pd.DataFrame(0.0, index=f.index, columns=todas)
    partes[pts_r.columns] += w_r * pts_r * 100 / sum(r.peso for r in regras)
    partes[fatia.columns] += w_m * fatia.mul(nota_m, axis=0)

    nota = w_r * nota_r + w_m * nota_m
    return nota, nota_r, nota_m, partes, contrib


def pontuar(f: pd.DataFrame, regras: list[Regra], modelo: ModeloRisco, cfg: dict) -> pd.DataFrame:
    f = f.reset_index(drop=True)
    nota, nota_r, nota_m, partes, contrib = decompor(f, regras, modelo, cfg)
    textos, textos_prot = cfg.get("textos", {}), cfg.get("textos_protecao", {})

    saida = []
    for i, linha in f.iterrows():
        dados = linha.to_dict()
        p = partes.loc[i]
        por_cat = {c: float(p[[v for v in p.index if CATEGORIA_FEATURE.get(v) == c]].sum()) for c in CATEGORIAS}
        motivo = max(por_cat, key=por_cat.get)
        fatores = [{"variavel": v, "categoria": CATEGORIA_FEATURE.get(v, "Outros"), "pontos": round(float(p[v]), 1),
                    "valor": _num(dados.get(v)), "texto": _texto(textos.get(v), dados, v)}
                   for v in p.sort_values(ascending=False).index if p[v] >= 1.0][:4]
        prot = contrib.loc[i].sort_values()
        protecoes = [{"variavel": v, "texto": _texto(textos_prot.get(v), dados, v)}
                     for v in prot.index if prot[v] < -0.2 and v in textos_prot][:3]
        saida.append({
            "cliente_id": int(dados["cliente_id"]),
            "nota": round(float(nota[i]), 1),
            "nota_regras": round(float(nota_r[i]), 1),
            "nota_modelo": round(float(nota_m[i]), 1),
            "faixa": faixa(float(nota[i]), cfg["faixas"]),
            "motivo_principal": motivo,
            "pontos_por_categoria": {k: round(v, 1) for k, v in por_cat.items()},
            "fatores": fatores,
            "protecoes": protecoes,
        })
    return pd.DataFrame(saida)


def _num(x: Any) -> float | None:
    try:
        v = float(x)
        return None if np.isnan(v) else round(v, 3)
    except (TypeError, ValueError):
        return None

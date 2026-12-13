"""Modelo leve: regressão logística sobre as variáveis padronizadas.

Por que regressão logística: com poucos cancelamentos, um modelo simples generaliza melhor e
cada previsão se decompõe exatamente em contribuições por variável (coeficiente × valor
padronizado), que é o valor SHAP de um modelo linear. Isso dá o "porquê" de cada nota.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression


@dataclass
class ModeloRisco:
    variaveis: list[str]
    usa_log: dict[str, bool]
    medianas: dict[str, float]
    medias: dict[str, float]
    desvios: dict[str, float]
    coef: dict[str, float]
    intercepto: float
    retiradas: list[str] = field(default_factory=list)
    controles: list[str] = field(default_factory=list)  # entram no cálculo, não viram motivo

    def _z(self, f: pd.DataFrame) -> pd.DataFrame:
        z = pd.DataFrame(index=f.index)
        for v in self.variaveis:
            x = f[v].astype(float).fillna(self.medianas[v])
            if self.usa_log[v]:
                x = np.log1p(x.clip(lower=0))
            z[v] = (x - self.medias[v]) / self.desvios[v]
        return z

    def contribuicoes(self, f: pd.DataFrame) -> pd.DataFrame:
        """Quanto cada variável empurra o risco (em log-odds) em relação a um cliente médio."""
        z = self._z(f)
        return z * pd.Series(self.coef)

    def probabilidade(self, f: pd.DataFrame) -> pd.Series:
        logit = self.contribuicoes(f).sum(axis=1) + self.intercepto
        return 1 / (1 + np.exp(-logit))

    def como_dict(self) -> dict:
        return self.__dict__.copy()


def _ajustar(treino: pd.DataFrame, variaveis: list[str], usa_log: dict[str, bool], C: float, alvo: str
             ) -> ModeloRisco:
    medianas, medias, desvios, cols = {}, {}, {}, {}
    for v in variaveis:
        x = treino[v].astype(float)
        medianas[v] = float(x.median())
        x = x.fillna(medianas[v])
        if usa_log[v]:
            x = np.log1p(x.clip(lower=0))
        medias[v] = float(x.mean())
        desvios[v] = float(x.std()) or 1.0
        cols[v] = (x - medias[v]) / desvios[v]
    # class_weight="balanced": os cancelamentos são raros; isso evita que o modelo os ignore.
    # A saída vira um índice de risco relativo (0,5 = cliente típico), não uma chance calibrada.
    lr = LogisticRegression(C=C, class_weight="balanced", max_iter=2000)
    lr.fit(pd.DataFrame(cols), treino[alvo])
    return ModeloRisco(variaveis, {v: usa_log[v] for v in variaveis}, medianas, medias, desvios,
                       dict(zip(variaveis, lr.coef_[0].astype(float))), float(lr.intercept_[0]))


def treinar(treino: pd.DataFrame, config_modelo: dict, alvo: str = "cancelou") -> ModeloRisco:
    """Treina e retira, uma a uma, as variáveis com sinal contrário ao esperado."""
    variaveis = [v["nome"] for v in config_modelo["variaveis"]]
    usa_log = {v["nome"]: bool(v.get("log")) for v in config_modelo["variaveis"]}
    sinal = {v["nome"]: int(v.get("sinal", 0)) for v in config_modelo["variaveis"]}
    C = float(config_modelo.get("C", 0.3))
    retiradas: list[str] = []
    while True:
        m = _ajustar(treino, variaveis, usa_log, C, alvo)
        erradas = {v: c for v, c in m.coef.items() if sinal[v] and np.sign(c) == -sinal[v]}
        if not erradas:
            m.retiradas = retiradas
            m.controles = [v["nome"] for v in config_modelo["variaveis"] if v.get("explicar") is False]
            return m
        pior = max(erradas, key=lambda v: abs(erradas[v]))
        variaveis.remove(pior)
        retiradas.append(pior)

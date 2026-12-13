"""Nota por regras ponderadas: explicável desde o primeiro dia e funciona com pouco dado.

Cada regra transforma uma variável numa fração de 0 a 1 (rampa linear entre "começa a
preocupar" e "risco máximo") e multiplica pelo peso. A soma dos pontos dá a nota de 0 a 100.
Os limites vêm de percentis da base de treino, então se ajustam sozinhos à base real.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .features import CATEGORIA_FEATURE


@dataclass
class Regra:
    feature: str
    categoria: str
    peso: float
    inicio: float  # valor a partir do qual o risco começa a contar
    fim: float     # valor em que o risco chega ao máximo (pode ser menor que inicio: "menos é pior")

    def fracao(self, x: pd.Series) -> pd.Series:
        denom = self.fim - self.inicio
        if denom == 0:
            denom = 1.0 if self.fim >= 0 else -1.0
        return ((x - self.inicio) / denom).clip(0, 1).fillna(0)


def calibrar(config_regras: list[dict], treino: pd.DataFrame) -> list[Regra]:
    regras = []
    for r in config_regras:
        col = treino[r["feature"]]
        if "rampa_valores" in r:
            ini, fim = r["rampa_valores"]
        else:
            p_ini, p_fim = r["rampa"]
            ini, fim = float(np.percentile(col, p_ini)), float(np.percentile(col, p_fim))
            if ini == fim:  # variável muito concentrada num valor: abre a rampa em 1 unidade
                fim = ini + (1 if p_fim > p_ini else -1)
        regras.append(Regra(r["feature"], r.get("categoria", CATEGORIA_FEATURE.get(r["feature"], "Outros")),
                            float(r["peso"]), float(ini), float(fim)))
    return regras


def pontuar(regras: list[Regra], f: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    """Devolve a nota (0-100) e os pontos de cada regra por cliente."""
    pontos = pd.DataFrame({r.feature: r.fracao(f[r.feature]) * r.peso for r in regras}, index=f.index)
    total_pesos = sum(r.peso for r in regras)
    nota = pontos.sum(axis=1) * 100 / total_pesos
    return nota, pontos

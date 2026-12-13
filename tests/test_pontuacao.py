"""Nota, explicação, ação e qualidade mínima da validação."""

from __future__ import annotations

import numpy as np
import pandas as pd

from central_cx import features, playbooks, pontuacao, regras
from central_cx.config import carregar
from central_cx.ingestao import extrair_tudo
from central_cx.modelo import treinar


def _treinado(ambiente):
    cfg = carregar("modelo")
    tabelas, _ = extrair_tudo(diretorio_csv=ambiente["dados"] / "raw")
    datas = list(pd.date_range("2025-04-01", "2026-09-01", freq="MS"))
    fotos = features.historico(tabelas, datas, 60, cfg["tolerancia_atraso_dias"])
    return cfg, tabelas, fotos, regras.calibrar(cfg["regras"], fotos), treinar(fotos, cfg["modelo"])


def test_partes_somam_a_nota(ambiente):
    cfg, _, fotos, rg, md = _treinado(ambiente)
    amostra = fotos.sample(300, random_state=1)
    nota, nota_r, nota_m, partes, contrib = pontuacao.decompor(amostra, rg, md, cfg)
    tem_positivo = contrib.drop(columns=md.controles).clip(lower=0).sum(axis=1) > 0
    assert np.allclose(partes.sum(axis=1)[tem_positivo], nota[tem_positivo])
    assert nota.between(0, 100).all()


def test_modelo_respeita_sinais_esperados(ambiente):
    cfg, *_, md = _treinado(ambiente)
    sinal = {v["nome"]: v.get("sinal", 0) for v in cfg["modelo"]["variaveis"]}
    for v, c in md.coef.items():
        assert sinal[v] == 0 or np.sign(c) != -sinal[v], v


def test_fatores_tem_texto_legivel(ambiente):
    notas = ambiente["resultado"]["notas"]
    altos = notas[notas["faixa"] == "Alto"]
    assert len(altos) > 0
    for fatores in altos["fatores"]:
        assert fatores, "cliente de risco alto sem motivo"
        for f in fatores:
            assert "{" not in f["texto"] and "_" not in f["texto"], f["texto"]


def test_playbook_financeiro_publico():
    notas = pd.DataFrame([
        {"cliente_id": 1, "faixa": "Alto", "motivo_principal": "Financeiro"},
        {"cliente_id": 2, "faixa": "Alto", "motivo_principal": "Financeiro"},
        {"cliente_id": 3, "faixa": "Baixo", "motivo_principal": "Técnico"},
    ])
    clientes = pd.DataFrame({"cliente_id": [1, 2, 3], "tipo": ["Público", "Privado", "Privado"],
                             "mensalidade": [100.0, 5000.0, 50.0]})
    a = playbooks.sugerir(notas, clientes, carregar("playbooks")).set_index("cliente_id")
    assert "empenho" in a.loc[1, "acao"]
    assert "renegociação" in a.loc[2, "acao"]
    assert any("alto valor" in r for r in a.loc[2, "reforcos"])
    assert a.loc[3, "acao"] == "Acompanhamento de rotina"


def test_backtest_melhor_que_o_acaso(ambiente):
    m = ambiente["resultado"]["metricas"]
    h = m["abordagens"]["Híbrido"]
    assert h["auc"] > 0.65
    assert h["lift"] > 2
    assert m["faixas"]["Alto"]["taxa"] > m["faixas"]["Baixo"]["taxa"]

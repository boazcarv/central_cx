"""Variáveis sem vazamento de informação e com as regras de negócio esperadas."""

from __future__ import annotations

import pandas as pd

from central_cx import canonico, features


def _base() -> dict[str, pd.DataFrame]:
    clientes = pd.DataFrame({
        "cliente_id": [1, 2], "nome": ["A", "B"], "tipo": ["Privado", "Público"],
        "inicio_contrato": ["2024-01-15", "2024-03-01"], "prazo_meses": [12, 12], "mensalidade": [1000.0, 2000.0],
    })
    pontos = pd.DataFrame({"ponto_id": [10, 11, 20], "cliente_id": [1, 1, 2]})
    quedas = pd.DataFrame({
        "evento_id": [1, 2, 3], "ponto_id": [10, 11, 10], "cliente_id": [1, 1, 1],
        "tipo": ["Queda", "Queda", "Queda"],
        "inicio": ["2026-05-20 10:00", "2026-05-25 10:00", "2026-06-02 10:00"],  # a última é DEPOIS de t
        "fim": ["2026-05-20 12:00", "2026-05-25 10:30", "2026-06-02 20:00"],
    })
    chamados = pd.DataFrame({
        "chamado_id": [1, 2, 3], "cliente_id": [1, 1, 1], "categoria": ["Lentidão", "Lentidão", "Faturamento"],
        "aberto_em": ["2026-05-01", "2026-05-10", "2026-05-12"], "fechado_em": ["2026-05-02", "2026-05-11", None],
        "reaberto": [False, True, False], "csat": [None, 2.0, None],
    })
    pagamentos = pd.DataFrame({
        "fatura_id": [1, 2, 3, 4], "cliente_id": [1, 1, 2, 2],
        "emissao": ["2026-04-01", "2026-05-01", "2026-04-01", "2026-05-01"],
        "vencimento": ["2026-04-10", "2026-05-10", "2026-04-20", "2026-05-20"],
        "valor": [1000.0, 1000.0, 2000.0, 2000.0],
        "pago_em": ["2026-04-10", None, "2026-05-10", None],  # público paga com 20 dias: dentro da tolerância
    })
    cancelamentos = pd.DataFrame({"cancelamento_id": [9], "cliente_id": [2], "solicitado_em": ["2026-07-01"],
                                  "motivo": ["Corte de orçamento"]})
    tabelas, _ = canonico.validar({"clientes": clientes, "pontos": pontos, "quedas": quedas, "chamados": chamados,
                                   "pagamentos": pagamentos, "cancelamentos": cancelamentos})
    return features.preparar(tabelas)


T = pd.Timestamp("2026-06-01")


def test_eventos_depois_de_t_nao_entram():
    f = features.calcular(_base(), T).set_index("cliente_id")
    assert f.loc[1, "quedas_30d"] == 2
    assert f.loc[1, "minutos_fora_30d"] == 150  # 120 + 30; a queda de 02/06 fica de fora
    assert f.loc[1, "pct_pontos_afetados_30d"] == 1.0


def test_chamados_repetidos_reabertos_e_abertos():
    f = features.calcular(_base(), T).set_index("cliente_id")
    assert f.loc[1, "chamados_repetidos_60d"] == 1   # segundo chamado de Lentidão em 9 dias
    assert f.loc[1, "reabertos_90d"] == 1
    assert f.loc[1, "chamados_abertos"] == 1
    assert f.loc[1, "csat_medio_90d"] == 2.0


def test_tolerancia_de_atraso_do_setor_publico():
    f = features.calcular(_base(), T).set_index("cliente_id")
    # Privado: fatura de 10/05 sem pagamento há 22 dias -> atrasada e em aberto
    assert f.loc[1, "faturas_atrasadas_90d"] == 1
    assert f.loc[1, "meses_em_aberto"] == 1.0
    # Público: 20 dias de atraso está dentro dos 30 de tolerância
    assert f.loc[2, "faturas_atrasadas_90d"] == 0
    assert f.loc[2, "meses_em_aberto"] == 0


def test_rotulo_olha_so_para_frente():
    prep = _base()
    f = features.rotular(features.calcular(prep, T), prep["cancelamentos"], 60).set_index("cliente_id")
    assert f.loc[2, "cancelou"] == 1 and f.loc[1, "cancelou"] == 0
    depois = features.calcular(prep, pd.Timestamp("2026-07-15"))
    assert 2 not in set(depois["cliente_id"])  # quem já pediu cancelamento sai da lista


def test_renovacao_proxima():
    f = features.calcular(_base(), pd.Timestamp("2026-12-01")).set_index("cliente_id")
    assert f.loc[1, "dias_para_renovacao"] == (pd.Timestamp("2027-01-15") - pd.Timestamp("2026-12-01")).days
    assert f.loc[1, "renovacao_em_60d"] == 1

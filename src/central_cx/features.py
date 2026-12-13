"""Variáveis por cliente numa data de referência t.

Regra de ouro: só entra o que aconteceu ANTES de t. Assim, a mesma função serve para montar o
histórico de treino (vários t no passado) e para pontuar hoje, sem vazamento de informação.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

DIA = pd.Timedelta(days=1)

CATEGORIA_FEATURE = {
    "tendencia_quedas": "Técnico", "minutos_fora_por_ponto_30d": "Técnico", "quedas_por_ponto_30d": "Técnico",
    "pct_pontos_afetados_30d": "Técnico", "instabilidades_30d": "Técnico",
    "instabilidades_por_ponto_30d": "Técnico",
    "chamados_30d": "Atendimento", "chamados_repetidos_60d": "Atendimento", "reabertos_90d": "Atendimento",
    "tempo_medio_resolucao_h_90d": "Atendimento", "csat_medio_90d": "Atendimento", "chamados_abertos": "Atendimento",
    "meses_em_aberto": "Financeiro", "atraso_vs_historico": "Financeiro", "faturas_atrasadas_90d": "Financeiro",
    "renovacao_em_60d": "Relacionamento", "meses_de_casa": "Relacionamento", "n_pontos": "Relacionamento",
    "publico": "Relacionamento",
}

CSAT_NEUTRO = 4.3  # satisfação típica, usada quando o cliente não respondeu nenhuma pesquisa


def preparar(tabelas: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    """Pré-cálculos que não dependem de t (feitos uma vez só)."""
    t = {k: v.copy() for k, v in tabelas.items()}
    ch = t["chamados"].sort_values(["cliente_id", "categoria", "aberto_em"])
    anterior = ch.groupby(["cliente_id", "categoria"])["aberto_em"].shift(1)
    # Repetido = outro chamado do mesmo cliente e assunto nos 15 dias anteriores (só olha para trás)
    ch["repetido"] = (ch["aberto_em"] - anterior) <= pd.Timedelta(days=15)
    t["chamados"] = ch
    return t


def _contar(df: pd.DataFrame, col_data: str, t: pd.Timestamp, dias: int, filtro=None) -> pd.Series:
    m = (df[col_data] >= t - dias * DIA) & (df[col_data] < t)
    if filtro is not None:
        m &= filtro
    return df[m].groupby("cliente_id").size()


def calcular(tabelas: dict[str, pd.DataFrame], t: pd.Timestamp,
             tolerancia_atraso: dict[str, int] | None = None) -> pd.DataFrame:
    """Uma linha por cliente ativo em t (contrato iniciado e sem pedido de cancelamento antes de t)."""
    tolerancia_atraso = tolerancia_atraso or {"Privado": 5, "Público": 30}
    cli = tabelas["clientes"]
    canc = tabelas["cancelamentos"]
    saiu = set(canc.loc[canc["solicitado_em"] < t, "cliente_id"].astype(int))
    ativos = cli[(cli["inicio_contrato"] < t) & ~cli["cliente_id"].isin(saiu)].copy()
    f = pd.DataFrame(index=pd.Index(ativos["cliente_id"].astype(int), name="cliente_id"))

    # --- Contexto ---
    pontos = tabelas["pontos"].groupby("cliente_id").size()
    f["n_pontos"] = pontos.reindex(f.index).fillna(0).clip(lower=1)
    a = ativos.set_index(ativos["cliente_id"].astype(int))
    f["mensalidade"] = a["mensalidade"]
    f["publico"] = (a["tipo"] == "Público").astype(int)
    f["meses_de_casa"] = (t - a["inicio_contrato"]).dt.days / 30.44
    prazo = a["prazo_meses"].fillna(12).astype(int).clip(lower=1)
    ciclos = np.ceil(f["meses_de_casa"].clip(lower=0.01) / prazo)
    renovacao = [ini + pd.DateOffset(months=int(c * p)) for ini, c, p in zip(a["inicio_contrato"], ciclos, prazo)]
    f["dias_para_renovacao"] = [(r - t).days for r in renovacao]
    f["renovacao_em_60d"] = (f["dias_para_renovacao"] <= 60).astype(int)

    # --- Técnico ---
    q = tabelas["quedas"]
    q = q[(q["inicio"] < t) & (q["inicio"] >= t - 150 * DIA)]
    so_quedas = q["tipo"] == "Queda"
    f["quedas_30d"] = _contar(q, "inicio", t, 30, so_quedas).reindex(f.index).fillna(0)
    f["instabilidades_30d"] = _contar(q, "inicio", t, 30, ~so_quedas).reindex(f.index).fillna(0)
    janela = q[so_quedas]
    ini = janela["inicio"].clip(lower=t - 30 * DIA)
    fim = janela["fim"].fillna(t).clip(upper=t)
    minutos = ((fim - ini).dt.total_seconds() / 60).clip(lower=0)
    f["minutos_fora_30d"] = minutos.groupby(janela["cliente_id"]).sum().reindex(f.index).fillna(0)
    f["horas_fora_30d"] = f["minutos_fora_30d"] / 60
    rec = janela[janela["inicio"] >= t - 30 * DIA]
    f["pontos_afetados_30d"] = rec.groupby("cliente_id")["ponto_id"].nunique().reindex(f.index).fillna(0)
    f["pct_pontos_afetados_30d"] = (f["pontos_afetados_30d"] / f["n_pontos"]).clip(upper=1)
    f["quedas_por_ponto_30d"] = f["quedas_30d"] / f["n_pontos"]
    f["minutos_fora_por_ponto_30d"] = f["minutos_fora_30d"] / f["n_pontos"]
    f["instabilidades_por_ponto_30d"] = f["instabilidades_30d"] / f["n_pontos"]
    f["disponibilidade_30d"] = 1 - f["minutos_fora_30d"] / (f["n_pontos"] * 30 * 1440)
    eventos_30 = f["quedas_30d"] + f["instabilidades_30d"]
    anteriores = q[(q["inicio"] < t - 30 * DIA) & (q["inicio"] >= t - 120 * DIA)].groupby("cliente_id").size()
    base_mensal = (anteriores.reindex(f.index).fillna(0) / 3)
    # Quantas vezes o último mês ficou acima do habitual do próprio cliente (com suavização)
    f["tendencia_quedas"] = (eventos_30 + 1) / (base_mensal + 1)

    # --- Atendimento ---
    ch = tabelas["chamados"]
    ch = ch[(ch["aberto_em"] < t) & (ch["aberto_em"] >= t - 120 * DIA)]
    f["chamados_30d"] = _contar(ch, "aberto_em", t, 30).reindex(f.index).fillna(0)
    f["chamados_90d"] = _contar(ch, "aberto_em", t, 90).reindex(f.index).fillna(0)
    f["chamados_repetidos_60d"] = _contar(ch, "aberto_em", t, 60, ch["repetido"].fillna(False)) \
        .reindex(f.index).fillna(0)
    c90 = ch[ch["aberto_em"] >= t - 90 * DIA]
    fechado_antes = c90["fechado_em"] < t
    # Só sabemos que foi reaberto se o chamado já fechou antes de t
    f["reabertos_90d"] = c90[c90["reaberto"].fillna(False) & fechado_antes].groupby("cliente_id").size() \
        .reindex(f.index).fillna(0)
    duracao_h = (c90["fechado_em"].where(fechado_antes, t) - c90["aberto_em"]).dt.total_seconds() / 3600
    f["tempo_medio_resolucao_h_90d"] = duracao_h.groupby(c90["cliente_id"]).mean().reindex(f.index).fillna(0)
    csat = c90.loc[fechado_antes & c90["csat"].notna()]
    f["csat_respostas_90d"] = csat.groupby("cliente_id").size().reindex(f.index).fillna(0)
    f["csat_medio_90d"] = csat.groupby("cliente_id")["csat"].mean().reindex(f.index).fillna(CSAT_NEUTRO)
    abertos = tabelas["chamados"]
    abertos = abertos[(abertos["aberto_em"] < t) & ~(abertos["fechado_em"] < t)]
    f["chamados_abertos"] = abertos.groupby("cliente_id").size().reindex(f.index).fillna(0)

    # --- Financeiro ---
    pg = tabelas["pagamentos"]
    pg = pg[pg["vencimento"] < t].copy()
    pg["pago_ate_t"] = pg["pago_em"] < t
    pg["atraso_dias"] = ((pg["pago_em"].where(pg["pago_ate_t"], t) - pg["vencimento"]).dt.days).clip(lower=0)
    tipo_cli = a["tipo"].reindex(pg["cliente_id"].astype(int)).to_numpy()
    tol = pd.Series(tipo_cli).map(tolerancia_atraso).fillna(5).to_numpy()
    pg["atrasada"] = pg["atraso_dias"] > tol
    rec90 = pg[pg["vencimento"] >= t - 90 * DIA]
    hist = pg[(pg["vencimento"] < t - 90 * DIA) & (pg["vencimento"] >= t - 455 * DIA)]
    f["atraso_medio_90d"] = rec90.groupby("cliente_id")["atraso_dias"].mean().reindex(f.index).fillna(0)
    atraso_hist = hist.groupby("cliente_id")["atraso_dias"].median().reindex(f.index)
    f["atraso_habitual"] = atraso_hist.fillna(f["atraso_medio_90d"])
    f["atraso_vs_historico"] = (f["atraso_medio_90d"] - f["atraso_habitual"]).clip(lower=0)
    f["faturas_atrasadas_90d"] = rec90[rec90["atrasada"]].groupby("cliente_id").size().reindex(f.index).fillna(0)
    em_aberto = pg[~pg["pago_ate_t"] & pg["atrasada"]]
    f["valor_em_aberto"] = em_aberto.groupby("cliente_id")["valor"].sum().reindex(f.index).fillna(0)
    f["meses_em_aberto"] = f["valor_em_aberto"] / f["mensalidade"]

    f["data_ref"] = t
    return f.reset_index()


def rotular(f: pd.DataFrame, cancelamentos: pd.DataFrame, horizonte_dias: int) -> pd.DataFrame:
    """Rótulo: o cliente pediu cancelamento entre t e t + horizonte?"""
    t = f["data_ref"].iloc[0]
    fim = t + horizonte_dias * DIA
    janela = cancelamentos[(cancelamentos["solicitado_em"] >= t) & (cancelamentos["solicitado_em"] < fim)]
    motivo = janela.drop_duplicates("cliente_id").set_index(janela.drop_duplicates("cliente_id")["cliente_id"]
                                                                .astype(int))["motivo"]
    f = f.copy()
    f["cancelou"] = f["cliente_id"].isin(motivo.index).astype(int)
    f["motivo_real"] = f["cliente_id"].map(motivo)
    return f


def historico(tabelas: dict[str, pd.DataFrame], datas: list[pd.Timestamp], horizonte_dias: int,
              tolerancia_atraso: dict[str, int] | None = None) -> pd.DataFrame:
    """Fotos mensais com rótulo, para treinar e validar."""
    prep = preparar(tabelas)
    fotos = [rotular(calcular(prep, t, tolerancia_atraso), prep["cancelamentos"], horizonte_dias) for t in datas]
    return pd.concat(fotos, ignore_index=True)

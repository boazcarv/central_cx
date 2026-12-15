"""Motor de risco de churn: features 30/60/90d, classificador temporal sem vazamento,
perfis (Técnico / Financeiro / Relacionamento / Misto), explicações e playbook.

Uso:  uv run python -m pipeline.build_risk_engine

Pré-requisito: data/interim/*.parquet gerados por ``pipeline.auditoria_dados``
(é executado automaticamente se os parquets não existirem).

Desenho (anti-vazamento)
------------------------
* **Snapshots mensais** ``t`` (1º dia de cada mês, 2024-12-01 … 2026-06-01). Em cada ``t``
  as features usam somente eventos com timestamp ``< t`` (janelas [t-30d, t), [t-60d, t), [t-90d, t)),
  e o estado de cada objeto é reconstruído *como era em t* (título em atraso em t, chamado
  aberto em t, incidente aberto em t, último contrato faturado antes de t).
* **Rótulo:** existe pedido em ``bitrix_cancelamentos`` com ``Criado em`` ∈ [t, t+90d).
  Como ``t ≤ Criado em``, toda feature de um exemplo positivo é anterior ao pedido.
* **Elegibilidade em t:** ponto já existente em t, sem pedido de cancelamento criado antes de t,
  cliente sem pedido de contrato completo antes de t.
* **Validação temporal com purga:** treino em t ≤ 2025-10-01 (rótulos terminam antes de 2026-01-01),
  teste em t ∈ [2026-01-01, 2026-06-01]. O modelo final é reajustado em todos os snapshots.
* Campos de snapshot sem histórico (``status_titulo`` do Omie, consumo de SLA por setor dos pontos,
  ``acknowledged``) **não** entram no modelo; o consumo de SLA por setor é usado apenas como evidência
  no corte.

Saídas
------
* ``app/data/risk_snapshot.json`` — snapshot consumido pelo front-end.
* ``reports/02_modelo_risco.md`` — desenho, métricas de validação e distribuição do scoring.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler

from pipeline.common import CUTOFF, INTERIM, REPORTS, ROOT, TZ

APP_DATA = ROOT / "app" / "data"
OUT_JSON = APP_DATA / "risk_snapshot.json"
OUT_TIMELINE = APP_DATA / "risk_timeline.json"
OUT_REPORT = REPORTS / "02_modelo_risco.md"

WINDOWS = (30, 60, 90)
HORIZON = pd.Timedelta(days=90)
T_SCORE = CUTOFF + pd.Timedelta(seconds=1)  # eventos "< T_SCORE" == eventos "<= corte"
OBS_DATES = pd.date_range("2024-12-01", "2026-06-01", freq="MS", tz=TZ)
TEST_START = pd.Timestamp("2026-01-01", tz=TZ)
FAR = pd.Timestamp("2100-01-01", tz=TZ)
RNG = 42

PROBLEMAS_TECNICOS = {"Indisponibilidade", "Oscilação", "Lentidão", "Perda de pacotes"}
VISITA_SEM_RESOLUCAO = {"Concluída com pendência", "Não concluída - cliente ausente"}

# Faixas de score (0–100). Score = 100·lift/(lift+K), lift = p / taxa-base.
SCORE_K = 3.0
FAIXAS = [(75, "VERMELHO CRÍTICO"), (55, "VERMELHO"), (35, "AMARELO"), (0, "VERDE")]
# Contribuição mínima (em log-odds) para uma fonte ser "relevante": +50% nas chances.
RELEVANCIA_LOGIT = math.log(1.5)

GRUPOS = ("tecnico", "financeiro", "relacionamento", "contexto")
PERFIL_NOME = {"tecnico": "Técnico", "financeiro": "Financeiro", "relacionamento": "Relacionamento", "misto": "Misto"}


# =========================================================================== dados


@dataclass
class Dados:
    empresas: pd.DataFrame  # index = cliente_id
    pontos: pd.DataFrame  # index = ponto_id
    inc: pd.DataFrame  # incidentes Zabbix pareados
    tk: pd.DataFrame  # chamados
    tit: pd.DataFrame  # títulos Omie (com cliente_id)
    inv: pd.DataFrame  # notas (faturamento) com data de emissão
    req: pd.DataFrame  # pedidos de cancelamento
    req_pts: pd.DataFrame  # pedidos explodidos por ponto


def carregar() -> Dados:
    if not (INTERIM / "zabbix_incidentes.parquet").exists():
        from pipeline import auditoria_dados

        auditoria_dados.main()

    rd = lambda n: pd.read_parquet(INTERIM / f"{n}.parquet")  # noqa: E731
    emp = rd("bitrix_empresas").rename(columns={"ID": "cliente_id"}).set_index("cliente_id")
    pts = rd("bitrix_pontos").rename(columns={"ID": "ponto_id", "Cliente (ID da empresa)": "cliente_id"})
    for c in ("SLA - Suporte Técnico", "SLA - NOC", "SLA - I&M Manutenção"):
        pts[c] = pd.to_numeric(pts[c], errors="coerce").fillna(0)
    pts = pts.set_index("ponto_id")

    inc = rd("zabbix_incidentes")
    inc = inc[inc["ts_inicio"] <= CUTOFF].copy()
    inc["rec"] = inc["ts_recuperacao"].fillna(FAR)
    inc["sla_min"] = inc["ponto_id"].map(pts["SLA (Em minutos)"])

    ch = rd("bitrix_chamados_suporte")
    tk = pd.DataFrame(
        {
            "id": ch["ID"],
            "ponto_id": ch["Pontos (ID do ponto)"],
            "cliente_id": ch["Cliente (ID da empresa)"],
            "criado": ch["Data Criação do Ticket"],
            "fechado": ch["Data de fechamento"],
            "prazo": ch["[Suporte] - Prazo (SLA)"],
            "repetido": ch["Título"].fillna("").str.strip().str.endswith("(Negócio repetido)"),
            "tecnico": ch["[Suporte] - Problema"].isin(PROBLEMAS_TECNICOS),
            "visita_falha": ch["Status de conclusão da visita"].isin(VISITA_SEM_RESOLUCAO),
            "visita": ch["Status de conclusão da visita"].notna(),
            "fb_neg": ch["Feedback da visita"].eq("Negativo"),
            "problema": ch["[Suporte] - Problema"],
            "causa": ch["[Suporte] - Causa Raiz"].fillna("Não informada"),
            "etapa": ch["Etapa"],
        }
    )
    tk = tk[tk["criado"] <= CUTOFF].copy()
    tk["fech_eff"] = tk["fechado"].fillna(FAR)

    oc = rd("omie_clientes")[["codigo_cliente_omie", "cnpj_norm"]]
    cnpj2cli = emp.reset_index().set_index("cnpj_norm")["cliente_id"]
    cr = rd("omie_contas_receber").merge(oc, left_on="codigo_cliente_fornecedor", right_on="codigo_cliente_omie")
    cr["cliente_id"] = cr["cnpj_norm"].map(cnpj2cli).astype("Int64")
    cr = cr[cr["cliente_id"].notna()]
    tit = cr.rename(
        columns={"data_emissao": "emissao", "data_vencimento": "venc", "data_pagamento": "pag", "valor_documento": "valor"}
    )[["cliente_id", "numero_documento_fiscal", "emissao", "venc", "pag", "valor"]].copy()
    tit["pag_eff"] = tit["pag"].fillna(FAR)
    tit["segmento"] = tit["cliente_id"].map(emp["Segmento da Empresa"])

    fat = rd("bitrix_faturamento")
    inv = fat.merge(
        tit[["numero_documento_fiscal", "emissao"]], left_on="Número NFCom", right_on="numero_documento_fiscal", how="left"
    )
    inv = inv.rename(
        columns={
            "Cliente (ID da empresa)": "cliente_id",
            "Vigência Fim": "vig_fim",
            "Vigência Início": "vig_ini",
            "Valor Bruto da Nota": "valor",
            "Quantidade de pontos faturados": "qtd_pontos",
        }
    )[["cliente_id", "emissao", "vig_ini", "vig_fim", "valor", "qtd_pontos", "Competência a Faturar"]]
    inv["emissao"] = inv["emissao"].fillna(inv["Competência a Faturar"])

    req = rd("bitrix_cancelamentos").rename(
        columns={
            "Cliente (ID da empresa)": "cliente_id",
            "Criado em": "criado",
            "[Cancelamento] - Tipo de cancelamento": "tipo",
            "[Sugerido] Categoria do motivo": "categoria",
            "[Cancelamento] - Motivo do cancelamento": "motivo",
        }
    )
    req = req[req["criado"] <= CUTOFF].copy()
    req["completo"] = req["tipo"].eq("Contrato completo")
    req_pts = req[["ID", "cliente_id", "criado", "completo", "Etapa", "pontos_ids"]].explode("pontos_ids")
    req_pts = req_pts.rename(columns={"pontos_ids": "ponto_id"}).dropna(subset=["ponto_id"])
    req_pts["ponto_id"] = req_pts["ponto_id"].astype("int64")

    # Início observável do ponto (Data Início Contrato não é confiável para 17 pontos — ver auditoria §3.2).
    inicio = pd.concat(
        [
            pts["Data Início Contrato"],
            pts["Criado em"],
            inc.groupby("ponto_id")["ts_inicio"].min(),
            tk.groupby("ponto_id")["criado"].min(),
        ],
        axis=1,
    ).min(axis=1)
    pts["inicio_obs"] = inicio.reindex(pts.index)

    return Dados(emp, pts, inc, tk, tit, inv, req, req_pts)


# =========================================================================== features


def _win(ts: pd.Series, t: pd.Timestamp, w: int) -> pd.Series:
    return (ts >= t - pd.Timedelta(days=w)) & (ts < t)


def elegiveis(t: pd.Timestamp, D: Dados) -> pd.Index:
    """Pontos ativos em t (existentes, sem pedido de cancelamento anterior a t)."""
    p = D.pontos
    ok = p["inicio_obs"] < t
    pedidos_ant = D.req_pts[D.req_pts["criado"] < t]
    ok &= ~p.index.isin(pedidos_ant["ponto_id"])
    cli_total = D.req[(D.req["criado"] < t) & D.req["completo"]]["cliente_id"]
    ok &= ~p["cliente_id"].isin(cli_total)
    return p.index[ok]


def feat_pontos(t: pd.Timestamp, D: Dados, idx: pd.Index) -> pd.DataFrame:
    """Métricas Zabbix + Bitrix por ponto, janelas 30/60/90 dias antes de t."""
    out = pd.DataFrame(index=idx)
    inc = D.inc[D.inc["ponto_id"].isin(idx) & (D.inc["ts_inicio"] < t)]
    tk = D.tk[D.tk["ponto_id"].isin(idx) & (D.tk["criado"] < t)]

    for w in WINDOWS:
        s = inc[_win(inc["ts_inicio"], t, w)]
        dur = (s["rec"].where(s["rec"] < t, t) - s["ts_inicio"]).dt.total_seconds() / 60
        s = s.assign(
            dur=dur,
            sev5=s["severity"].eq(5),
            sev45=s["severity"].ge(4),
            indisp=dur.where(s["severity"].eq(5), 0.0),
            estouro=(dur > s["sla_min"]) & s["severity"].ge(4),
        )
        g = s.groupby("ponto_id")
        out[f"z_incidentes_{w}d"] = g.size()
        out[f"z_sev5_{w}d"] = g["sev5"].sum()
        out[f"z_sev45_{w}d"] = g["sev45"].sum()
        out[f"z_indisp_min_{w}d"] = g["indisp"].sum()
        out[f"z_estouro_sla_{w}d"] = g["estouro"].sum()

        k = tk[_win(tk["criado"], t, w)]
        fech_ate_t = k["fech_eff"] < t
        viol = (fech_ate_t & (k["fech_eff"] > k["prazo"])) | (~fech_ate_t & (k["prazo"] < t))
        k = k.assign(
            viol=viol,
            visita_falha=k["visita_falha"] & fech_ate_t,
            fb_neg=k["fb_neg"] & fech_ate_t,
        )
        g = k.groupby("ponto_id")
        out[f"s_chamados_{w}d"] = g.size()
        out[f"s_tec_chamados_{w}d"] = g["tecnico"].sum()
        out[f"s_repetidos_{w}d"] = g["repetido"].sum()
        out[f"s_sla_violado_{w}d"] = g["viol"].sum()
        out[f"s_visita_sem_resolucao_{w}d"] = g["visita_falha"].sum()
        out[f"s_feedback_neg_{w}d"] = g["fb_neg"].sum()

    aberto = inc[inc["rec"] >= t]
    out["z_incidentes_abertos"] = aberto.groupby("ponto_id").size()
    out["z_aberto_max_min"] = ((t - aberto["ts_inicio"]).dt.total_seconds() / 60).groupby(aberto["ponto_id"]).max()
    tab = tk[tk["fech_eff"] >= t]
    out["s_abertos"] = tab.groupby("ponto_id").size()
    out["s_abertos_fora_prazo"] = tab[tab["prazo"] < t].groupby("ponto_id").size()
    out = out.fillna(0.0).astype(float)
    out["z_sem_eventos_hist"] = (~out.index.isin(inc["ponto_id"])).astype(float)
    out["p_sla_min"] = D.pontos.loc[idx, "SLA (Em minutos)"].astype(float)
    return out


def feat_financeiro(t: pd.Timestamp, D: Dados, clientes: pd.Index) -> pd.DataFrame:
    """Títulos Omie reconstruídos em t (status em t, não o snapshot ``status_titulo``)."""
    tit = D.tit[D.tit["emissao"] < t]
    out = pd.DataFrame(index=clientes)
    od = tit[(tit["venc"] < t) & (tit["pag_eff"] >= t)]
    od = od.assign(dias=(t - od["venc"]).dt.days)
    g = od.groupby("cliente_id")
    out["f_titulos_atraso"] = g.size()
    out["f_valor_atraso"] = g["valor"].sum()
    out["f_max_dias_atraso"] = g["dias"].max()
    out["f_titulos_atraso_15d"] = g["dias"].apply(lambda x: (x > 15).sum())

    pago = tit[tit["pag_eff"] < t]
    pago = pago.assign(atraso=(pago["pag"] - pago["venc"]).dt.days.clip(lower=0))
    for w in WINDOWS:
        p = pago[_win(pago["pag"], t, w)]
        g = p.groupby("cliente_id")["atraso"]
        out[f"f_atraso_medio_{w}d"] = g.mean()
        out[f"f_pct_pago_atraso_{w}d"] = g.apply(lambda x: (x > 0).mean())
    base = pago[(pago["pag"] >= t - pd.Timedelta(days=365)) & (pago["pag"] < t - pd.Timedelta(days=90))]
    out["f_atraso_medio_base"] = base.groupby("cliente_id")["atraso"].mean()
    ano = pago[pago["pag"] >= t - pd.Timedelta(days=365)]
    seg_med = ano.groupby("segmento")["atraso"].median()
    seg = D.empresas.loc[clientes, "Segmento da Empresa"]
    out["f_mediana_segmento"] = seg.map(seg_med).astype(float)

    out[["f_titulos_atraso", "f_valor_atraso", "f_max_dias_atraso", "f_titulos_atraso_15d"]] = out[
        ["f_titulos_atraso", "f_valor_atraso", "f_max_dias_atraso", "f_titulos_atraso_15d"]
    ].fillna(0)
    a90 = out["f_atraso_medio_90d"]
    out["f_quebra_pontualidade"] = (a90 - out["f_atraso_medio_base"]).fillna(0)
    out["f_atraso_vs_segmento"] = (a90 - out["f_mediana_segmento"]).fillna(0)
    for w in WINDOWS:
        out[f"f_atraso_medio_{w}d"] = out[f"f_atraso_medio_{w}d"].fillna(out["f_atraso_medio_base"]).fillna(0)
        out[f"f_pct_pago_atraso_{w}d"] = out[f"f_pct_pago_atraso_{w}d"].fillna(0)
    out["f_atraso_medio_base"] = out["f_atraso_medio_base"].fillna(out["f_atraso_medio_90d"])
    return out.astype(float)


def feat_contexto(t: pd.Timestamp, D: Dados, clientes: pd.Index, n_pontos: pd.Series) -> pd.DataFrame:
    emp = D.empresas.loc[clientes]
    out = pd.DataFrame(index=clientes)
    inv = D.inv[D.inv["emissao"] < t].sort_values("emissao")
    last = inv.groupby("cliente_id").tail(1).set_index("cliente_id")
    # Cada cliente tem uma única vigência em todas as notas; ~60% dos ativos seguem faturados após o fim
    # (prorrogação tácita). Separa "a vencer" (agravante) de "vencida em prorrogação" (contexto neutro).
    dias = ((last["vig_fim"] - t).dt.days).reindex(clientes)
    out["c_dias_vigencia_fim"] = dias.clip(-365, 730).fillna(730)
    out["c_vigencia_ate_90d"] = dias.between(0, 90).astype(float)
    out["c_vigencia_vencida"] = (dias < 0).astype(float)
    out["c_valor_mensal"] = last["valor"].reindex(clientes).fillna(0)
    out["c_n_pontos"] = n_pontos.reindex(clientes).fillna(0)
    out["c_b2g"] = emp["Segmento da Empresa"].eq("B2G").astype(float)
    out["c_mesotech"] = emp["Empresa do Contrato"].eq("Mesotech").astype(float)
    out["c_sla_base_h"] = emp["SLA Base"].str.extract(r"(\d+)")[0].astype(float)
    out["c_tempo_casa_anos"] = ((t - emp["Criado em"]).dt.days / 365.25).clip(lower=0)
    prev = D.req[D.req["criado"] < t]
    out["c_pedidos_previos"] = prev.groupby("cliente_id").size().reindex(clientes).fillna(0)
    out["c_pontos_cancelados_previos"] = (
        D.req_pts[D.req_pts["criado"] < t].groupby("cliente_id").size().reindex(clientes).fillna(0)
    )
    return out.astype(float)


def snapshot(t: pd.Timestamp, D: Dados, pontos_idx: pd.Index | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Features por ponto e por cliente em t."""
    idx = elegiveis(t, D) if pontos_idx is None else pontos_idx
    fp = feat_pontos(t, D, idx)
    fp.insert(0, "cliente_id", D.pontos.loc[idx, "cliente_id"].astype("int64"))

    soma = [c for c in fp.columns if c.startswith(("z_", "s_")) and c not in ("z_sem_eventos_hist", "z_aberto_max_min")]
    g = fp.groupby("cliente_id")
    fc = g[soma].sum()
    fc["z_aberto_max_min"] = g["z_aberto_max_min"].max()
    fc["z_max_indisp_ponto_90d"] = g["z_indisp_min_90d"].max()
    fc["z_pct_pontos_incid_30d"] = g["z_incidentes_30d"].apply(lambda x: (x > 0).mean())
    n_pontos = g.size()
    clientes = fc.index
    fc = fc.join(feat_financeiro(t, D, clientes)).join(feat_contexto(t, D, clientes, n_pontos))
    fc["f_valor_atraso_rel"] = (fc["f_valor_atraso"] / fc["c_valor_mensal"].replace(0, np.nan)).fillna(0)
    for w in WINDOWS:  # intensidade por ponto (clientes grandes acumulam contagens)
        fc[f"z_incidentes_por_ponto_{w}d"] = fc[f"z_incidentes_{w}d"] / fc["c_n_pontos"]
        fc[f"s_chamados_por_ponto_{w}d"] = fc[f"s_chamados_{w}d"] / fc["c_n_pontos"]

    # Contexto do cliente replicado no ponto.
    ctx_cols = [c for c in fc.columns if c.startswith(("f_", "c_"))]
    cli_cols = ["z_incidentes_por_ponto_90d", "s_chamados_por_ponto_90d", "s_repetidos_90d", "s_sla_violado_90d"]
    fp = fp.join(fc[ctx_cols], on="cliente_id").join(fc[cli_cols].add_prefix("cli_"), on="cliente_id")
    return fp, fc


def rotulos(t: pd.Timestamp, D: Dados, fp: pd.DataFrame, fc: pd.DataFrame) -> tuple[pd.Series, pd.Series]:
    fim = min(t + HORIZON, T_SCORE)
    r = D.req[(D.req["criado"] >= t) & (D.req["criado"] < fim)]
    rp = D.req_pts[(D.req_pts["criado"] >= t) & (D.req_pts["criado"] < fim)]
    return (
        pd.Series(fp.index.isin(rp["ponto_id"]).astype(int), index=fp.index),
        pd.Series(fc.index.isin(r["cliente_id"]).astype(int), index=fc.index),
    )


# =========================================================================== modelagem


def grupo(col: str) -> str:
    if col.startswith(("z_", "cli_z_", "s_tec_")):
        return "tecnico"
    if col.startswith(("s_", "cli_s_")):
        return "relacionamento"
    if col.startswith("f_"):
        return "financeiro"
    return "contexto"


def _slog(x):
    return np.sign(x) * np.log1p(np.abs(x))


def candidatos() -> dict:
    return {
        "logistic_regression": make_pipeline(
            FunctionTransformer(_slog), StandardScaler(), LogisticRegression(alpha=3.0, max_iter=3000)
        ),
        "hist_gradient_boosting": HistGradientBoostingClassifier(
            learning_rate=0.03, max_iter=150, max_depth=2, min_samples_leaf=200, l2_regularization=5.0, random_state=RNG
        ),
    }


def metricas(y: np.ndarray, p: np.ndarray) -> dict:
    n = len(y)
    k = max(1, int(round(0.10 * n)))
    top = np.argsort(-p)[:k]
    base = y.mean()
    return {
        "n": int(n),
        "positivos": int(y.sum()),
        "taxa_base": round(float(base), 4),
        "roc_auc": round(float(roc_auc_score(y, p)), 4),
        "average_precision": round(float(average_precision_score(y, p)), 4),
        "brier": round(float(brier_score_loss(y, p)), 5),
        "precisao_top10pct": round(float(y[top].mean()), 4),
        "recall_top10pct": round(float(y[top].sum() / max(1, y.sum())), 4),
        "lift_top10pct": round(float(y[top].mean() / base), 2) if base else None,
    }


def treinar(nivel: str, X: pd.DataFrame, y: pd.Series, datas: pd.Series) -> tuple[object, list[str], dict]:
    cols = list(X.columns)
    tr = (datas + HORIZON <= TEST_START).to_numpy()
    te = (datas >= TEST_START).to_numpy()
    res = {}
    for nome, mdl in candidatos().items():
        mdl.fit(X[tr], y[tr])
        p = mdl.predict_proba(X[te])[:, 1]
        res[nome] = metricas(y[te].to_numpy(), p)
        print(f"  [{nivel}] {nome}: AUC={res[nome]['roc_auc']} AP={res[nome]['average_precision']}")
    escolhido = max(res, key=lambda k: res[k]["average_precision"])
    final = candidatos()[escolhido].fit(X, y)
    info = {
        "modelo": escolhido,
        "validacao_holdout": res,
        "treino_snapshots": [d.date().isoformat() for d in sorted(datas[tr].unique())],
        "teste_snapshots": [d.date().isoformat() for d in sorted(datas[te].unique())],
        "n_treino": int(tr.sum()),
        "positivos_treino": int(y[tr].sum()),
        "n_teste": int(te.sum()),
        "positivos_teste": int(y[te].sum()),
        "n_total": int(len(y)),
        "positivos_total": int(y.sum()),
        "taxa_base": float(y.mean()),
        "features": cols,
    }
    # Importância por grupo: queda de AP no holdout ao neutralizar o grupo (modelo de treino).
    mdl = candidatos()[escolhido].fit(X[tr], y[tr])
    ap0 = average_precision_score(y[te], mdl.predict_proba(X[te])[:, 1])
    imp = {}
    for gname in GRUPOS:
        gc = [c for c in cols if grupo(c) == gname]
        if not gc:
            continue
        Xn = X[te].copy()
        Xn[gc] = X[tr][gc].median().to_numpy()
        imp[gname] = round(float(ap0 - average_precision_score(y[te], mdl.predict_proba(Xn)[:, 1])), 4)
    info["importancia_grupos_queda_ap"] = imp
    return final, cols, info


def logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def contribuicoes(mdl, X: pd.DataFrame, ref: pd.Series) -> pd.DataFrame:
    """Contribuição de cada fonte (log-odds): logit(p) − logit(p com a fonte neutralizada na mediana)."""
    base = logit(mdl.predict_proba(X)[:, 1])
    out = pd.DataFrame(index=X.index)
    for gname in GRUPOS:
        gc = [c for c in X.columns if grupo(c) == gname]
        Xn = X.copy()
        Xn[gc] = ref[gc].to_numpy()
        out[gname] = base - logit(mdl.predict_proba(Xn)[:, 1])
    return out


def score_de(p: np.ndarray | pd.Series, base: float) -> np.ndarray:
    lift = np.asarray(p, dtype=float) / base
    return np.round(100 * lift / (lift + SCORE_K), 1)


def faixa_de(score: float) -> str:
    for lim, nome in FAIXAS:
        if score >= lim:
            return nome
    return "VERDE"


# =========================================================================== textos


def brl(v: float) -> str:
    return ("R$ {:,.2f}".format(v)).replace(",", "X").replace(".", ",").replace("X", ".")


def fdata(ts) -> str:
    return pd.Timestamp(ts).strftime("%d/%m/%Y")


def fdh(ts) -> str:
    return pd.Timestamp(ts).strftime("%d/%m/%Y %H:%M")


def num(v: float, casas: int = 1) -> str:
    return f"{v:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v: float, casas: int = 1) -> str:
    return num(100 * v, casas) + "%"


def horas(minutos: float) -> str:
    return f"{num(minutos / 60)} h" if minutos >= 60 else f"{minutos:.0f} min"


PRAZO_DIAS = {  # prazo base por faixa (dias corridos a partir do corte)
    "VERMELHO CRÍTICO": 1,
    "VERMELHO": 3,
    "AMARELO": 7,
    "VERDE": 30,
}


def acao(texto: str, dono: str, faixa: str, fator: float = 1.0) -> dict:
    dias = max(1, int(round(PRAZO_DIAS[faixa] * fator)))
    return {
        "acao": texto,
        "dono": dono,
        "prazo_dias": dias,
        "prazo": (CUTOFF.normalize() + pd.Timedelta(days=dias)).date().isoformat(),
    }


def classificar_perfil(contrib: dict, sinais: dict, elevado: bool) -> tuple[str, list[str], bool]:
    """Perfil dominante a partir das contribuições (log-odds) de cada fonte + sinais brutos.

    Uma fonte só é "relevante" se o risco do cliente estiver elevado (faixa ≥ AMARELO), se a fonte
    aumentar as chances em ≥ 50% e se houver sinal observado; clientes VERDE recebem a fonte dominante.
    """
    fontes = ("tecnico", "financeiro", "relacionamento")
    relevantes = [g for g in fontes if elevado and contrib[g] >= RELEVANCIA_LOGIT and sinais[g]]
    agravante = sinais["vigencia_proxima"] or sinais["pedido_previo"]
    if len(relevantes) >= 2 or (relevantes and agravante and contrib["contexto"] >= RELEVANCIA_LOGIT / 2):
        return "misto", relevantes, agravante
    if relevantes:
        return relevantes[0], relevantes, agravante
    # Sem fonte relevante: perfil = fonte de maior pressão (com sinal observado, se houver).
    cand = [g for g in fontes if sinais[g]] or list(fontes)
    return max(cand, key=lambda g: contrib[g]), [], agravante


def evidencias_cliente(c: pd.Series, pts: pd.DataFrame, extra: dict) -> list[dict]:
    ev = []
    # ---------------- Zabbix
    if c["z_incidentes_90d"] > 0:
        trend = ""
        m30, m90 = c["z_incidentes_30d"], c["z_incidentes_90d"] / 3
        if m90 > 0 and m30 >= 1.5 * m90 and c["z_incidentes_30d"] >= 3:
            trend = f" — tendência de alta: {int(c['z_incidentes_30d'])} só nos últimos 30 dias (média mensal {num(m90)})"
        ev.append(
            {
                "fonte": "Zabbix",
                "grupo": "tecnico",
                "texto": (
                    f"{int(c['z_incidentes_90d'])} incidentes nos últimos 90 dias "
                    f"({int(c['z_sev5_90d'])} de indisponibilidade/sev. 5), somando "
                    f"{horas(c['z_indisp_min_90d'])} de indisponibilidade em "
                    f"{int(round(c['z_pct_pontos_incid_30d'] * c['c_n_pontos']))} de {int(c['c_n_pontos'])} ponto(s) com falha em 30 dias{trend}."
                ),
            }
        )
    if c["z_estouro_sla_90d"] > 0:
        ev.append(
            {
                "fonte": "Zabbix",
                "grupo": "tecnico",
                "texto": f"{int(c['z_estouro_sla_90d'])} incidente(s) sev. ≥4 com duração acima do SLA contratado do ponto em 90 dias.",
            }
        )
    for a in extra["abertos"]:
        ev.append(
            {
                "fonte": "Zabbix",
                "grupo": "tecnico",
                "texto": (
                    f"Incidente ATIVO no corte (r_eventid=0): \"{a['name']}\" (sev. {a['severity']}) em "
                    f"{a['ponto']} desde {fdh(a['inicio'])} — {horas(a['duracao_min'])} até 31/08/2026 23:59."
                ),
            }
        )
    if extra["sla_setor"]:
        s = extra["sla_setor"]
        ev.append(
            {
                "fonte": "Bitrix24",
                "grupo": "tecnico",
                "texto": (
                    f"Consumo acumulado de SLA por setor entre os 10% mais altos da base no ponto {s['ponto']}: "
                    f"{num(s['consumo_min'], 0)} min ({num(s['pct'] / 100)}× o SLA de {s['sla_min']} min; "
                    f"maior setor: {s['setor']})."
                ),
            }
        )
    # ---------------- Bitrix (relacionamento)
    sinais_rel = c["s_repetidos_90d"] + c["s_sla_violado_90d"] + c["s_visita_sem_resolucao_90d"] + c["s_feedback_neg_90d"]
    if sinais_rel > 0 or c["s_chamados_90d"] >= 3:
        partes = [f"{int(c['s_chamados_90d'])} chamado(s) em 90 dias ({int(c['s_tec_chamados_90d'])} técnico(s))"]
        if c["s_repetidos_90d"]:
            partes.append(f"{int(c['s_repetidos_90d'])} reincidente(s) \"(Negócio repetido)\"")
        if c["s_sla_violado_90d"]:
            partes.append(f"{int(c['s_sla_violado_90d'])} com SLA de atendimento descumprido")
        if c["s_visita_sem_resolucao_90d"]:
            partes.append(f"{int(c['s_visita_sem_resolucao_90d'])} visita(s) técnica(s) sem resolução")
        if c["s_feedback_neg_90d"]:
            partes.append(f"{int(c['s_feedback_neg_90d'])} feedback(s) negativo(s) de visita")
        ev.append({"fonte": "Bitrix24", "grupo": "relacionamento", "texto": "; ".join(partes) + "."})
    if c["s_abertos"] > 0:
        ev.append(
            {
                "fonte": "Bitrix24",
                "grupo": "relacionamento",
                "texto": f"{int(c['s_abertos'])} chamado(s) ainda aberto(s) no corte, {int(c['s_abertos_fora_prazo'])} já fora do prazo de SLA.",
            }
        )
    # ---------------- Omie
    seg = extra["segmento"]
    if c["f_titulos_atraso"] > 0:
        ev.append(
            {
                "fonte": "Omie",
                "grupo": "financeiro",
                "texto": (
                    f"{int(c['f_titulos_atraso'])} título(s) ATRASADO(s) no corte somando {brl(c['f_valor_atraso'])} "
                    f"({num(c['f_valor_atraso_rel'])}× a mensalidade); maior atraso: {int(c['f_max_dias_atraso'])} dias."
                ),
            }
        )
    if c["f_quebra_pontualidade"] >= 5 or c["f_atraso_vs_segmento"] >= 7:
        ev.append(
            {
                "fonte": "Omie",
                "grupo": "financeiro",
                "texto": (
                    f"Quebra de pontualidade: atraso médio de pagamento de {c['f_atraso_medio_90d']:.0f} dias nos últimos 90 dias "
                    f"vs {c['f_atraso_medio_base']:.0f} dias no histórico do cliente "
                    f"(mediana do segmento {seg}: {c['f_mediana_segmento']:.0f} dias)."
                ),
            }
        )
    # ---------------- Contrato
    d = extra["dias_vigencia"]
    if d is not None and 0 <= d <= 120:
        ev.append(
            {
                "fonte": "Bitrix24",
                "grupo": "contexto",
                "texto": f"Vigência do contrato termina em {fdata(extra['vig_fim'])} ({d} dias após o corte) — janela de renovação.",
            }
        )
    elif d is not None and d < 0 and extra["elevado"]:
        ev.append(
            {
                "fonte": "Bitrix24",
                "grupo": "contexto",
                "texto": (
                    f"Vigência formal encerrada em {fdata(extra['vig_fim'])}; contrato segue faturado em prorrogação "
                    "sem aditivo de renovação registrado."
                ),
            }
        )
    for r in extra["pedidos"]:
        ev.append(
            {
                "fonte": "Bitrix24",
                "grupo": "contexto",
                "texto": (
                    f"Pedido de cancelamento {r['tipo'].lower()} criado em {fdata(r['criado'])} "
                    f"(etapa: {r['etapa']}; motivo: {r['categoria']})."
                ),
            }
        )
    return ev


INTERPRETACAO = {
    "tecnico": (
        "O risco é puxado pela qualidade da conexão: a frequência e a duração das falhas monitoradas pelo Zabbix "
        "estão acima do padrão da base e tendem a ser percebidas pelo cliente como serviço instável — motivo "
        "recorrente nos pedidos de cancelamento por instabilidade."
    ),
    "financeiro": (
        "O risco é puxado pelo comportamento de pagamento: atraso e mudança no padrão de pontualidade costumam "
        "anteceder renegociação de contrato ou corte por orçamento."
    ),
    "relacionamento": (
        "O risco é puxado pela experiência de atendimento: chamados reincidentes, SLA de suporte descumprido "
        "ou visitas sem resolução sinalizam desgaste com o suporte, mesmo quando a rede está estável."
    ),
    "misto": (
        "Várias fontes apontam na mesma direção ao mesmo tempo; a combinação é o cenário que historicamente "
        "mais antecede pedidos de cancelamento e exige coordenação entre áreas."
    ),
}
INTENSIDADE = {
    "VERMELHO CRÍTICO": "Risco crítico de pedido de cancelamento nos próximos 90 dias",
    "VERMELHO": "Risco alto de pedido de cancelamento nos próximos 90 dias",
    "AMARELO": "Risco moderado, acima da média da base",
    "VERDE": "Risco baixo, dentro do padrão da base",
}


def interpretacao(perfil: str, faixa: str, relevantes: list[str], agravante_txt: str | None, p: float, base: float) -> str:
    txt = f"{INTENSIDADE[faixa]} (probabilidade estimada {pct(p)}, {num(p / base)}× a taxa base de {pct(base)}). "
    if faixa == "VERDE" and not relevantes:
        txt += "Nenhuma fonte isolada eleva o risco de forma relevante; os sinais abaixo são para acompanhamento. "
    else:
        txt += INTERPRETACAO[perfil] + " "
        if perfil == "misto" and relevantes:
            txt += "Fontes relevantes: " + ", ".join(PERFIL_NOME[g] for g in relevantes) + ". "
    if agravante_txt:
        txt += f"Agravante: {agravante_txt}."
    return txt.strip()


def playbook(perfil: str, relevantes: list[str], faixa: str, c: pd.Series, extra: dict) -> list[dict]:
    """Ações práticas com dono entre as 4 frentes da Interjato: NOC, Comercial, Projetos e Financeiro."""
    acoes: list[dict] = []
    alvo = relevantes if perfil == "misto" else [perfil]
    top_pts = ", ".join(extra["top_pontos_tecnicos"][:3]) or "pontos com mais falhas"
    if faixa == "VERDE" and not relevantes:
        if extra["abertos"]:
            acoes.append(acao("Encerrar o incidente ativo no corte e confirmar normalização com o cliente.", "NOC", "VERMELHO"))
        if extra["radar"]:
            acoes.append(
                acao(
                    f"Abordagem preventiva: NOC informa o cliente sobre a instabilidade em {extra['radar'][0]['ponto_curto']} antes que ele reclame.",
                    "NOC",
                    "VERMELHO",
                )
            )
        acoes.append(acao("Manter monitoramento automático e check-in de relacionamento no ciclo regular.", "Comercial", faixa))
        return acoes
    if perfil == "misto" or faixa == "VERMELHO CRÍTICO":
        acoes.append(
            acao(
                "Conduzir o plano de recuperação da conta com NOC, Projetos e Financeiro e agendar reunião executiva com o cliente.",
                "Comercial",
                faixa,
            )
        )
    if "tecnico" in alvo:
        if extra["abertos"]:
            acoes.append(acao("Tratar com prioridade o(s) incidente(s) ativo(s) no corte e informar o cliente da previsão de normalização.", "NOC", faixa, 0.5))
        acoes.append(acao(f"Análise de causa raiz das falhas recorrentes em {top_pts} (link, equipamento, última milha).", "NOC", faixa))
        acoes.append(
            acao(f"Reavaliar a solução técnica de {top_pts} (rota, última milha, redundância, equipamento) e propor adequação.", "Projetos", faixa, 2)
        )
        acoes.append(acao("Contato proativo com o cliente apresentando diagnóstico e plano de estabilização.", "Comercial", faixa, 1.5))
        if c["z_estouro_sla_90d"] > 0:
            acoes.append(acao("Calcular crédito/abatimento por descumprimento de SLA e validar com o Comercial antes que o cliente solicite.", "Financeiro", faixa, 2))
    if "financeiro" in alvo:
        if extra["segmento"] == "B2G":
            acoes.append(acao("Confirmar empenho, dotação orçamentária e fluxo de liquidação com o fiscal do contrato do órgão.", "Financeiro", faixa))
        else:
            acoes.append(acao("Notificar o financeiro do cliente e propor parcelamento ou nova data de vencimento para os títulos.", "Financeiro", faixa))
        acoes.append(acao("Investigar com o cliente se o atraso esconde insatisfação com o serviço ou corte de custos.", "Comercial", faixa, 1.5))
    if "relacionamento" in alvo:
        alvos = [x for x, n in (("reincidentes", c["s_repetidos_90d"]), ("com SLA descumprido", c["s_sla_violado_90d"] + c["s_abertos_fora_prazo"])) if n]
        alvo_txt = " e ".join(alvos) if alvos else "dos últimos 90 dias"
        acoes.append(acao(f"Revisar os chamados {alvo_txt} e definir a solução definitiva.", "NOC", faixa))
        if c["s_visita_sem_resolucao_90d"] > 0:
            acoes.append(acao("Agendar nova visita técnica para as pendências não resolvidas.", "NOC", faixa))
            acoes.append(acao("Reavaliar a viabilidade técnica da solução nos pontos com visita sem resolução.", "Projetos", faixa, 2))
        acoes.append(acao("Retornar ao cliente com o plano de solução e acompanhar o SLA de atendimento por 30 dias.", "Comercial", faixa, 1.5))
    d = extra["dias_vigencia"]
    if d is not None and 0 <= d <= 120:
        acoes.append(acao("Iniciar negociação antecipada de renovação contratual com proposta de valor.", "Comercial", faixa, 2))
    elif d is not None and d < 0:
        acoes.append(acao("Formalizar aditivo de renovação do contrato em prorrogação tácita.", "Comercial", faixa, 3))
    if extra["pedidos"]:
        acoes.append(acao("Acionar retenção sobre o pedido de cancelamento parcial em andamento (evitar evolução para contrato completo).", "Comercial", faixa, 0.5))
    # remove duplicatas preservando ordem
    vistos, final = set(), []
    for a in acoes:
        if a["acao"] not in vistos:
            vistos.add(a["acao"])
            final.append(a)
    return final


# =========================================================================== mobilização / radar / comunicação

SETORES = ("NOC", "Comercial", "Projetos", "Financeiro")
SETOR_DESC = {
    "NOC": "Operações",
    "Comercial": "ponto focal de retenção",
    "Projetos": "reavaliação técnica da solução",
    "Financeiro": "notificação e acompanhamento",
}
SLA_TRIAGEM_H = 24
RADAR_DIAS = 14  # janela curta do radar de atendimento proativo
RADAR_MIN_INCIDENTES = 3


def setor_lider(perfil: str, relevantes: list[str], ordem: dict, extra: dict) -> tuple[str, str]:
    """Setor que lidera a triagem conforme o perfil (os 4 setores são sempre notificados).

    Misto: lidera o setor da fonte relevante de maior peso; o Comercial segue como ponto focal de retenção.
    """
    base = perfil
    if perfil == "misto":
        cand = relevantes or ["tecnico", "financeiro", "relacionamento"]
        base = min(cand, key=lambda g: ordem[g])
    sufixo = f" (fonte de maior peso no perfil Misto)" if perfil == "misto" else ""
    if base == "tecnico":
        if extra["abertos"] or extra["radar"]:
            return "NOC", "falha técnica aguda: incidente ativo ou concentração recente de alarmes" + sufixo
        return "Projetos", "falha técnica crônica: recorrência em 90 dias pede reavaliação da solução" + sufixo
    if base == "financeiro":
        return "Financeiro", "atraso ou quebra de pontualidade no Omie" + sufixo
    return "Comercial", "reincidência, SLA de atendimento ou visitas sem resolução" + sufixo


def papeis_setores(c: pd.Series, extra: dict, acoes: list[dict]) -> dict[str, str]:
    pts_txt = ", ".join(extra["top_pontos_tecnicos"][:2])
    if extra["abertos"]:
        noc = f"Tratar {len(extra['abertos'])} incidente(s) ativo(s) em {', '.join(sorted({_curto(a['ponto']) for a in extra['abertos']}))}."
    elif extra["radar"]:
        r = extra["radar"][0]
        noc = f"Investigar {r['incidentes']} alarmes em {RADAR_DIAS} dias em {r['ponto_curto']} e acionar o cliente preventivamente."
    elif c["z_incidentes_90d"] > 0:
        noc = f"Causa raiz de {int(c['z_incidentes_90d'])} incidentes em 90 dias" + (f" ({pts_txt})." if pts_txt else ".")
    else:
        noc = "Monitoramento reforçado dos pontos por 30 dias (sem incidentes recentes)."
    if c["z_incidentes_90d"] > 0 or c["s_visita_sem_resolucao_90d"] > 0:
        proj = "Reavaliar a solução técnica (última milha, redundância, equipamento)" + (f" de {pts_txt}." if pts_txt else ".")
    else:
        proj = "Ciência; validar se há demanda de upgrade ou adequação da solução."
    if c["f_titulos_atraso"] > 0:
        fin = f"Acompanhar {int(c['f_titulos_atraso'])} título(s) em atraso ({brl(c['f_valor_atraso'])}) e propor negociação."
    elif c["f_quebra_pontualidade"] >= 5:
        fin = f"Monitorar a pontualidade (pagando {c['f_quebra_pontualidade']:.0f} dias mais tarde que o histórico)."
    elif c["z_estouro_sla_90d"] > 0:
        fin = "Sem pendências; pré-calcular crédito por SLA técnico descumprido."
    else:
        fin = "Ciência; sem pendências financeiras no Omie."
    prox_com = next((a for a in acoes if a["dono"] == "Comercial"), None)
    com = "Ponto focal da retenção: contato com o cliente" + (f" até {fdata(pd.Timestamp(prox_com['prazo']))}." if prox_com else ".")
    if extra["pedidos"]:
        com += " Há pedido de cancelamento parcial em andamento."
    return {"NOC": noc, "Comercial": com, "Projetos": proj, "Financeiro": fin}


def mobilizacao(perfil: str, relevantes: list[str], ordem: dict, faixa: str, c: pd.Series, extra: dict, acoes: list[dict]) -> dict | None:
    """Alerta multi-setor (24h de SLA de triagem). Clientes VERDE só entram se o radar proativo os marcar."""
    em_risco = faixa != "VERDE"
    if not em_risco and not extra["radar"]:
        return None
    lider, motivo = setor_lider(perfil, relevantes, ordem, extra) if em_risco else ("NOC", "atendimento proativo (cliente VERDE com concentração recente de alarmes e chamados)")
    notificados = list(SETORES) if em_risco else ["NOC", "Comercial"]
    papeis = papeis_setores(c, extra, acoes)
    if not em_risco:
        papeis["Comercial"] = "Acompanhar a abordagem preventiva do NOC e reforçar o contato de relacionamento."
    return {
        "tipo": "risco" if em_risco else "preventivo",
        "setor_lider": lider,
        "motivo_lider": motivo,
        "setores_notificados": notificados,
        "sla_triagem_horas": SLA_TRIAGEM_H,
        "alerta_em": CUTOFF.isoformat(),
        "prazo_triagem": (CUTOFF + pd.Timedelta(hours=SLA_TRIAGEM_H)).isoformat(),
        "papeis": {s: papeis[s] for s in notificados},
    }


def radar_proativo(D: "Dados", pontos_ativos: pd.Index) -> dict[int, list[dict]]:
    """Pontos com concentração de alarmes Zabbix e chamados na janela curta (independe do Omie)."""
    t0 = CUTOFF - pd.Timedelta(days=RADAR_DIAS)
    inc = D.inc[(D.inc["ts_inicio"] > t0) & D.inc["ponto_id"].isin(pontos_ativos)]
    tk = D.tk[(D.tk["criado"] > t0) & D.tk["ponto_id"].isin(pontos_ativos)]
    zi = inc.groupby("ponto_id").agg(n=("eventid", "size"), sev=("severity", "max"), ult=("ts_inicio", "max"))
    ab = inc[inc["aberto_no_corte"].fillna(False).astype(bool)].groupby("ponto_id").size()
    ti = tk.groupby("ponto_id").size()
    df = zi.join(ti.rename("chamados"), how="inner")
    df["abertos"] = ab.reindex(df.index).fillna(0).astype(int)
    df = df[(df["n"] >= RADAR_MIN_INCIDENTES) | (df["abertos"] > 0)]
    tipos = inc.groupby("ponto_id")["name"].agg(lambda x: x.value_counts().index[0])
    out: dict[int, list[dict]] = {}
    for pid, r in df.sort_values(["n", "chamados"], ascending=False).iterrows():
        nome = D.pontos.loc[pid, "Nome do Ponto"]
        out.setdefault(int(D.pontos.loc[pid, "cliente_id"]), []).append(
            {
                "ponto_id": int(pid),
                "ponto": nome,
                "ponto_curto": _curto(nome),
                "municipio": D.pontos.loc[pid, "Município do Ponto"],
                "incidentes": int(r["n"]),
                "incidentes_abertos": int(r["abertos"]),
                "chamados": int(r["chamados"]),
                "severidade_max": int(r["sev"]),
                "alarme_principal": tipos.get(pid),
                "ultimo_alarme": r["ult"],
            }
        )
    return out


def dores_cliente(D: "Dados", cid: int, pontos_ids: pd.Index) -> dict:
    """Problemas técnicos e de suporte recorrentes do cliente nos últimos 90 dias (Mapa de Dores)."""
    t0 = CUTOFF - HORIZON
    tk = D.tk[(D.tk["cliente_id"] == cid) & (D.tk["criado"] > t0)]
    viol = (tk["fech_eff"] > tk["prazo"]) & (tk["prazo"] <= CUTOFF)
    ch = (
        tk.assign(viol=viol)
        .groupby(["problema", "causa"])
        .agg(n=("id", "size"), repetidos=("repetido", "sum"), sla_violado=("viol", "sum"), visita_falha=("visita_falha", "sum"))
        .reset_index()
    )
    inc = D.inc[D.inc["ponto_id"].isin(pontos_ids) & (D.inc["ts_inicio"] > t0)]
    fim = inc["rec"].where(inc["rec"] <= CUTOFF, CUTOFF)
    zb = (
        inc.assign(min_=(fim - inc["ts_inicio"]).dt.total_seconds() / 60, sev5=inc["severity"].eq(5))
        .groupby("name")
        .agg(n=("eventid", "size"), indisp_min=("min_", "sum"), sev5=("sev5", "sum"), pontos=("ponto_id", "nunique"))
        .reset_index()
    )
    return {
        "chamados": [
            {"problema": r.problema, "causa": r.causa, "n": r.n, "repetidos": r.repetidos, "sla_violado": r.sla_violado, "visita_sem_resolucao": r.visita_falha}
            for r in ch.itertuples()
        ],
        "zabbix": [{"alarme": r.name, "n": r.n, "indisp_min": r.indisp_min, "sev5": r.sev5, "pontos": r.pontos} for r in zb.itertuples()],
    }


def comunicacao(item: dict, extra: dict, mob: dict) -> dict:
    """Rascunhos prontos (WhatsApp, SMS, e-mail) enviados pelo Bitrix24. Contatos ficam como variáveis
    do CRM: os dados são fictícios e nenhuma mensagem é enviada nesta fase."""
    marca = "Mesotech" if item["empresa_contrato"] == "Mesotech" else "Interjato"
    if extra["abertos"]:
        a = extra["abertos"][0]
        ponto, municipio = a["ponto"], next((p["municipio"] for p in item["pontos"] if p["id"] == a["ponto_id"]), "")
        status_noc = f"em tratamento ({a['name'].lower()} desde {fdh(a['inicio'])})"
        status_noc_curto = "ocorrência em tratamento"
    elif extra["radar"]:
        r = extra["radar"][0]
        ponto, municipio = r["ponto"], r["municipio"]
        status_noc = f"em análise ({r['incidentes']} alarmes nos últimos {RADAR_DIAS} dias), com monitoramento reforçado"
        status_noc_curto = "em análise com monitoramento reforçado"
    elif extra["top_pontos_tecnicos"]:
        nome = next(p for p in item["pontos"] if _curto(p["nome"]) == extra["top_pontos_tecnicos"][0])
        ponto, municipio = nome["nome"], nome["municipio"]
        status_noc = "em análise de causa raiz das instabilidades dos últimos 90 dias"
        status_noc_curto = "análise de causa raiz em andamento"
    else:
        ponto, municipio = None, None
        status_noc = "operação normal, sem ocorrências ativas"
        status_noc_curto = "operação normal"
    prox_com = next((a for a in item["acoes"] if a["dono"] == "Comercial"), None)
    data_com = fdata(pd.Timestamp(prox_com["prazo"])) if prox_com else fdata(pd.Timestamp(mob["prazo_triagem"]))
    status_com = f"seu consultor comercial entrará em contato até {data_com}"
    financeiro = item["perfil"] == "Financeiro" and item["financeiro"]["titulos_atrasados"] > 0
    ponto_txt = f"o ponto {_curto(ponto)} ({municipio})" if ponto else "os seus serviços"

    if financeiro and not extra["abertos"]:
        assunto = f"{marca} | Acompanhamento da sua conta"
        ponto_txt = "a sua conta e os seus serviços"
        wa = (
            f"Olá, {{{{contato_principal}}}}! Aqui é a equipe {marca}. Identificamos {item['financeiro']['titulos_atrasados']} "
            f"título(s) em aberto e queremos ajudar a encontrar a melhor condição para regularização. "
            f"Status do NOC: {status_noc_curto}. Além disso, {status_com}. Podemos conversar por aqui?"
        )
        sms = f"{marca}: temos uma proposta para regularizar titulos em aberto. Contato do consultor ate {data_com}. Duvidas: responda este SMS."
    else:
        assunto = f"{marca} | Atualização sobre {('o ponto ' + _curto(ponto)) if ponto else 'seus serviços'}"
        wa = (
            f"Olá, {{{{contato_principal}}}}! Aqui é o NOC {marca}. Estamos acompanhando de perto {ponto_txt}. "
            f"Status do NOC: {status_noc}. Para alinharmos os próximos passos, {status_com}. "
            "Se preferir, responda aqui mesmo."
        )
        sms = (
            f"{marca}: NOC acompanhando {('ponto ' + _curto(ponto)) if ponto else 'seus servicos'} - {status_noc_curto}. "
            f"Consultor comercial fara contato ate {data_com}."
        )
    corpo = (
        f"Olá, {{{{contato_principal}}}},\n\n"
        f"Queremos manter você informado sobre {ponto_txt}.\n\n"
        f"• Status NOC (Operações): {status_noc}.\n"
        f"• Status Comercial: {status_com}, com o plano de ação para a sua conta.\n"
    )
    if financeiro:
        corpo += f"• Financeiro: há {item['financeiro']['titulos_atrasados']} título(s) em aberto; podemos propor parcelamento ou nova data de vencimento.\n"
    corpo += f"\nSe preferir, responda este e-mail ou fale com {{{{responsavel_comercial}}}}.\n\nAtenciosamente,\nEquipe {marca}"
    return {
        "ponto_afetado": ponto,
        "status_noc": status_noc,
        "status_comercial": status_com,
        "variaveis": ["{{contato_principal}}", "{{responsavel_comercial}}", "{{telefone_whatsapp}}", "{{email_contato}}"],
        "canais": [
            {
                "canal": "WhatsApp",
                "provedor": "API Oficial WhatsApp Business (Meta) via Canal Aberto do Bitrix24",
                "metodo_sugerido": "imopenlines.crm.message.add",
                "destino": "{{telefone_whatsapp}}",
                "mensagem": wa,
            },
            {
                "canal": "SMS",
                "provedor": "Provedor de SMS (API) registrado no Bitrix24 (messageservice)",
                "metodo_sugerido": "crm.activity.add (provedor SMS)",
                "destino": "{{telefone_whatsapp}}",
                "mensagem": sms,
            },
            {
                "canal": "E-mail",
                "provedor": "Google Workspace (caixa conectada ao Bitrix24)",
                "metodo_sugerido": "crm.activity.add (TYPE_ID = 4, e-mail)",
                "destino": "{{email_contato}}",
                "assunto": assunto,
                "mensagem": corpo,
            },
        ],
    }


# =========================================================================== JSON helpers


def limpo(v):
    if isinstance(v, dict):
        return {k: limpo(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [limpo(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        if not np.isfinite(v):
            return None
        v = float(v)
        if v.is_integer() and abs(v) < 2**53:
            return int(v)
        return round(v, 4) if abs(v) < 1 else round(v, 2)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return None if pd.isna(v) else v.isoformat()
    if v is pd.NA or v is pd.NaT:
        return None
    return v


def janelas(row: pd.Series, campos: dict[str, str]) -> dict:
    return {f"{w}d": {nome: row[f"{base}_{w}d"] for nome, base in campos.items()} for w in WINDOWS}


METR_PONTO = {
    "incidentes": "z_incidentes",
    "incidentes_sev5": "z_sev5",
    "incidentes_sev45": "z_sev45",
    "indisponibilidade_min": "z_indisp_min",
    "estouros_sla_tecnico": "z_estouro_sla",
    "chamados": "s_chamados",
    "chamados_tecnicos": "s_tec_chamados",
    "chamados_repetidos": "s_repetidos",
    "chamados_sla_violado": "s_sla_violado",
    "visitas_sem_resolucao": "s_visita_sem_resolucao",
    "feedback_negativo": "s_feedback_neg",
}
METR_FIN = {"atraso_medio_pagamento_dias": "f_atraso_medio", "pct_titulos_pagos_com_atraso": "f_pct_pago_atraso"}


# =========================================================================== cenários / integração / timeline

CENARIOS = {  # chave curta -> (rótulo, colunas zeradas)
    "i": ("Incidentes abertos resolvidos", ["z_incidentes_abertos", "z_aberto_max_min"]),
    "b": (
        "Boletos em atraso negociados",
        ["f_titulos_atraso", "f_valor_atraso", "f_max_dias_atraso", "f_titulos_atraso_15d", "f_valor_atraso_rel"],
    ),
    "c": ("Chamados abertos encerrados", ["s_abertos", "s_abertos_fora_prazo"]),
}


def simular_cenarios(mdl_c, mdl_p, fc, fp, cols_c, cols_p, base_c) -> dict[int, dict]:
    """Reaplica os modelos treinados com os sinais do cenário zerados (todas as 2^3 combinações).

    Os eventos continuam contando no histórico de 30/60/90 dias: resolver um incidente aberto zera
    apenas o estado "aberto no corte", não apaga a falha que já ocorreu.
    """
    out: dict[int, dict] = {cid: {} for cid in fc.index}
    chaves = [""]
    for k in CENARIOS:
        chaves += [x + k for x in chaves]
    for chave in chaves:
        c2, p2 = fc.copy(), fp.copy()
        for k in chave:
            for col in CENARIOS[k][1]:
                if col in c2:
                    c2[col] = 0.0
                if col in p2:
                    p2[col] = 0.0
        pc = mdl_c.predict_proba(c2[cols_c])[:, 1]
        pp = pd.Series(mdl_p.predict_proba(p2[cols_p])[:, 1], index=p2.index)
        mx = pp.groupby(p2["cliente_id"]).max().reindex(c2.index).fillna(0).to_numpy()
        prob = np.maximum(pc, mx)
        sc = score_de(prob, base_c)
        for cid, pr, s_ in zip(c2.index, prob, sc):
            out[cid][chave or "base"] = {"score": float(s_), "faixa": faixa_de(s_), "prob": float(pr)}
    return out


def motivo_resumido(c: pd.Series, perfil: str, ordem: dict, extra: dict) -> str:
    partes: dict[str, list[str]] = {g: [] for g in GRUPOS}
    if c["f_titulos_atraso"] > 0:
        partes["financeiro"].append(f"{int(c['f_titulos_atraso'])} boleto(s) em atraso ({brl(c['f_valor_atraso'])})")
    elif c["f_quebra_pontualidade"] >= 5:
        partes["financeiro"].append(f"pagando {c['f_quebra_pontualidade']:.0f}d mais tarde que o histórico")
    if extra["abertos"]:
        partes["tecnico"].append(f"{len(extra['abertos'])} incidente(s) ativo(s)")
    if c["z_incidentes_90d"] > 0:
        partes["tecnico"].append(f"{int(c['z_incidentes_90d'])} incidentes/90d ({horas(c['z_indisp_min_90d'])} indisp.)")
    rel = []
    if c["s_repetidos_90d"]:
        rel.append(f"{int(c['s_repetidos_90d'])} reincidente(s)")
    if c["s_sla_violado_90d"]:
        rel.append(f"{int(c['s_sla_violado_90d'])} SLA violado(s)")
    if c["s_visita_sem_resolucao_90d"]:
        rel.append(f"{int(c['s_visita_sem_resolucao_90d'])} visita(s) sem resolução")
    if rel:
        partes["relacionamento"].append(", ".join(rel))
    if extra["pedidos"]:
        partes["contexto"].append("cancelamento parcial em andamento")
    d = extra["dias_vigencia"]
    if d is not None and 0 <= d <= 90:
        partes["contexto"].append(f"vigência termina em {d}d")
    itens = [x for g in sorted(GRUPOS, key=lambda g: ordem[g]) for x in partes[g]]
    return " · ".join(itens[:3]) or "Sem sinais relevantes nos últimos 90 dias"


CATEGORIA_SUGERIDA = {
    "tecnico": "Instabilidade / qualidade do serviço",
    "financeiro": "Preço",
    "relacionamento": "Atendimento",
}


def payload_bitrix(item: dict, perfil: str, ordem: dict) -> dict:
    """Payload SIMULADO (nenhuma chamada é feita): card de risco, triagem multi-setor (SLA 24h),
    notificação dos setores, tarefas do playbook e rascunhos de comunicação com o cliente."""
    mob = item["mobilizacao"]
    dominante = perfil if perfil != "misto" else min(("tecnico", "financeiro", "relacionamento"), key=lambda g: ordem[g])
    criticos = [p["nome"] for p in item["pontos"] if p["faixa"] in ("VERMELHO", "VERMELHO CRÍTICO")][:5]
    prox = item["acoes"][0] if item["acoes"] else None
    grupo = lambda s_: f"<grupo:{s_}>"  # noqa: E731
    card = {
        "entityTypeId": 1040,
        "fields": {
            "title": f"[{'Risco ' + item['faixa'] if mob['tipo'] == 'risco' else 'Atendimento proativo'}] {item['nome']}",
            "companyId": item["id"],
            "stageId": "DT1040_7:NEW",
            "assignedById": grupo(mob["setor_lider"]),
            "observers": [grupo(s_) for s_ in mob["setores_notificados"] if s_ != mob["setor_lider"]],
            "opportunity": item["valor_mensal"],
            "currencyId": "BRL",
            "[Sugerido] Score de risco": item["score"],
            "[Sugerido] Faixa de risco": item["faixa"],
            "[Sugerido] Probabilidade de cancelamento (90d)": round(item["probabilidade_90d"], 4),
            "[Sugerido] Perfil dominante": item["perfil"],
            "[Sugerido] Fontes relevantes": item["fontes_relevantes"],
            "[Sugerido] Categoria do motivo": CATEGORIA_SUGERIDA[dominante],
            "[Sugerido] Setor líder": mob["setor_lider"],
            "[Sugerido] Setores mobilizados": mob["setores_notificados"],
            "[Sugerido] SLA de triagem (h)": mob["sla_triagem_horas"],
            "[Sugerido] Prazo de triagem": mob["prazo_triagem"],
            "[Sugerido] Atendimento proativo": item["atendimento_proativo"],
            "[Sugerido] Valor mensal impactado": item["valor_mensal"],
            "[Sugerido] Pontos críticos": criticos,
            "[Sugerido] Evidências": [e["texto"] for e in item["evidencias"]],
            "[Sugerido] Interpretação": item["interpretacao"],
            "[Sugerido] Dono da próxima ação": prox["dono"] if prox else None,
            "[Sugerido] Prazo da próxima ação": prox["prazo"] if prox else None,
            "[Sugerido] Data de corte do diagnóstico": CUTOFF.isoformat(),
        },
    }
    outros = [s_ for s_ in mob["setores_notificados"] if s_ != mob["setor_lider"]]
    triagem = {
        "metodo": "tasks.task.add",
        "payload": {
            "fields": {
                "TITLE": f"[Triagem {mob['sla_triagem_horas']}h] {item['nome']}: alinhar NOC, Comercial, Projetos e Financeiro"
                if mob["tipo"] == "risco"
                else f"[Triagem {mob['sla_triagem_horas']}h] {item['nome']}: abordagem preventiva NOC + Comercial",
                "RESPONSIBLE_ID": grupo(mob["setor_lider"]),
                "ACCOMPLICES": [grupo(s_) for s_ in outros],
                "DEADLINE": mob["prazo_triagem"],
                "PRIORITY": 2,
                "DESCRIPTION": "\n".join(f"{s_}: {t}" for s_, t in mob["papeis"].items()),
                "UF_CRM_TASK": [f"CO_{item['id']}"],
                "TAGS": ["churn-risk", "triagem-24h", mob["setor_lider"]],
            }
        },
    }
    notificacoes = [
        {
            "metodo": "im.notify.system.add",
            "payload": {
                "USER_ID": grupo(s_),
                "MESSAGE": (
                    f"{'[LÍDER] ' if s_ == mob['setor_lider'] else ''}{item['nome']} ({item['faixa']}, score {int(item['score'])}): "
                    f"{mob['papeis'][s_]} Triagem até {fdh(pd.Timestamp(mob['prazo_triagem']))}."
                ),
            },
        }
        for s_ in mob["setores_notificados"]
    ]
    tarefas = [
        {
            "metodo": "tasks.task.add",
            "payload": {
                "fields": {
                    "TITLE": a["acao"],
                    "RESPONSIBLE_ID": grupo(a["dono"]),
                    "DEADLINE": f"{a['prazo']}T18:00:00-03:00",
                    "UF_CRM_TASK": [f"CO_{item['id']}"],
                    "TAGS": ["churn-risk", item["perfil"].lower(), a["dono"]],
                }
            },
        }
        for a in item["acoes"]
    ]
    rascunhos = [
        {
            "metodo": ch_["metodo_sugerido"],
            "canal": ch_["canal"],
            "status": "rascunho (aguarda aprovação do Comercial)",
            "payload": {k: v for k, v in ch_.items() if k in ("destino", "assunto", "mensagem")},
        }
        for ch_ in item["comunicacao"]["canais"]
    ]
    return {
        "simulado": True,
        "destino": "Bitrix24",
        "observacao": "Payload ilustrativo; nenhuma chamada externa é realizada nesta fase (LGPD).",
        "chamadas": [{"metodo": "crm.item.add", "payload": card}, triagem, *notificacoes, *tarefas],
        "comunicacao_cliente": rascunhos,
    }


def _curto(nome: str) -> str:
    return nome.split(" - ", 1)[-1]


def linha_do_tempo(D: Dados, clientes: pd.Index, fp: pd.DataFrame) -> dict:
    """Eventos dos últimos 90 dias (até o corte) por cliente: Zabbix, Bitrix24 (chamados/SLA/cancelamento) e Omie."""
    ini = T_SCORE - pd.Timedelta(days=90)
    nome = D.pontos["Nome do Ponto"]
    pts_cli = fp.reset_index().groupby("cliente_id")["ponto_id"].apply(set)
    out: dict[str, list] = {str(c): [] for c in clientes}

    inc = D.inc[(D.inc["ts_inicio"] >= ini) & D.inc["cliente_id"].isin(clientes)]
    for r in inc.itertuples():
        if r.ponto_id not in pts_cli.get(r.cliente_id, ()):
            continue
        aberto = bool(r.aberto_no_corte)
        out[str(r.cliente_id)].append(
            {
                "fonte": "Zabbix",
                "tipo": "incidente",
                "t": r.ts_inicio,
                "fim": None if aberto else r.ts_recuperacao,
                "sev": int(r.severity),
                "titulo": r.name,
                "ponto": _curto(nome[r.ponto_id]),
                "ponto_id": int(r.ponto_id),
                "dur_min": float(r.duracao_min),
                "aberto": aberto,
            }
        )

    tk = D.tk[(D.tk["criado"] >= ini) & D.tk["cliente_id"].isin(clientes)]
    for r in tk.itertuples():
        if r.ponto_id not in pts_cli.get(r.cliente_id, ()):
            continue
        fechado = r.fech_eff <= CUTOFF
        violado = (fechado and r.fech_eff > r.prazo) or (not fechado and r.prazo <= CUTOFF)
        base = {"ponto": _curto(nome[r.ponto_id]), "ponto_id": int(r.ponto_id), "chamado_id": int(r.id)}
        out[str(r.cliente_id)].append(
            {
                "fonte": "Bitrix24",
                "tipo": "chamado",
                "t": r.criado,
                "fim": r.fechado if fechado else None,
                "prazo": r.prazo,
                "titulo": f"Chamado #{r.id} — {r.problema}" + (" (Negócio repetido)" if r.repetido else ""),
                "repetido": bool(r.repetido),
                "sla_violado": bool(violado),
                "visita_sem_resolucao": bool(r.visita_falha),
                "aberto": not fechado,
                **base,
            }
        )
        if violado:
            out[str(r.cliente_id)].append(
                {
                    "fonte": "Bitrix24",
                    "tipo": "sla_estourado",
                    "t": r.prazo,
                    "titulo": f"SLA estourado — chamado #{r.id}",
                    "atraso_min": float(((r.fech_eff if fechado else CUTOFF) - r.prazo).total_seconds() / 60),
                    **base,
                }
            )

    tit = D.tit[D.tit["cliente_id"].isin(clientes) & (D.tit["emissao"] <= CUTOFF)]
    em_aberto_atrasado = (tit["venc"] <= CUTOFF) & (tit["pag_eff"] > CUTOFF)
    tit = tit[((tit["venc"] >= ini) & (tit["venc"] <= CUTOFF)) | em_aberto_atrasado | ((tit["pag"] >= ini) & (tit["pag"] <= CUTOFF))]
    for r in tit.itertuples():
        pago = r.pag_eff <= CUTOFF
        if pago:
            dias = int((r.pag - r.venc).days)
            status = "pago_com_atraso" if dias > 0 else "pago_em_dia"
        else:
            dias = int((CUTOFF.normalize() - r.venc).days)
            status = "atrasado" if dias > 0 else "a_vencer"
        cid = str(r.cliente_id)
        out[cid].append(
            {
                "fonte": "Omie",
                "tipo": "vencimento",
                "t": r.venc,
                "titulo": f"NF {r.numero_documento_fiscal} — {brl(r.valor)}",
                "valor": float(r.valor),
                "status": status,
                "dias_atraso": max(dias, 0),
                "pagamento": r.pag if pago else None,
            }
        )
        if pago and dias > 0 and r.pag >= ini:
            out[cid].append(
                {
                    "fonte": "Omie",
                    "tipo": "pagamento_atrasado",
                    "t": r.pag,
                    "titulo": f"NF {r.numero_documento_fiscal} paga com {dias} dia(s) de atraso",
                    "valor": float(r.valor),
                    "dias_atraso": dias,
                }
            )

    req = D.req[D.req["cliente_id"].isin(clientes) & (D.req["criado"] >= ini)]
    for r in req.itertuples():
        out[str(r.cliente_id)].append(
            {
                "fonte": "Bitrix24",
                "tipo": "cancelamento",
                "t": r.criado,
                "titulo": f"Pedido de cancelamento ({r.tipo}) — {r.categoria}",
                "etapa": r.Etapa,
            }
        )
    for k in out:
        out[k].sort(key=lambda e: e["t"])
    return {
        "meta": {"inicio": ini.isoformat(), "fim": CUTOFF.isoformat(), "dias": 90},
        "clientes": out,
    }


# =========================================================================== main


def main() -> None:
    D = carregar()

    # ---------------------------------------------------------- base de treino histórica
    print("Gerando snapshots históricos…")
    P, C = [], []
    for t in OBS_DATES:
        fp, fc = snapshot(t, D)
        yp, yc = rotulos(t, D, fp, fc)
        P.append(fp.assign(_t=t, _y=yp))
        C.append(fc.assign(_t=t, _y=yc))
        print(f"  {t.date()}  pontos={len(fp):5d} (+{int(yp.sum())})  clientes={len(fc):4d} (+{int(yc.sum())})")
    P = pd.concat(P)
    C = pd.concat(C)

    cols_p = [c for c in P.columns if c not in ("cliente_id", "_t", "_y")]
    cols_c = [c for c in C.columns if c not in ("_t", "_y")]

    print("Treinando…")
    mdl_c, cols_c, info_c = treinar("cliente", C[cols_c], C["_y"], C["_t"])
    mdl_p, cols_p, info_p = treinar("ponto", P[cols_p], P["_y"], P["_t"])
    base_c, base_p = info_c["taxa_base"], info_p["taxa_base"]

    # Validação do agregado (cliente = max(modelo cliente, max ponto)) no holdout, com modelos de treino.
    tr_c = (C["_t"] + HORIZON <= TEST_START).to_numpy()
    te_c = (C["_t"] >= TEST_START).to_numpy()
    tr_p = (P["_t"] + HORIZON <= TEST_START).to_numpy()
    te_p = (P["_t"] >= TEST_START).to_numpy()
    mc = candidatos()[info_c["modelo"]].fit(C[cols_c][tr_c], C["_y"][tr_c])
    mp = candidatos()[info_p["modelo"]].fit(P[cols_p][tr_p], P["_y"][tr_p])
    Ct = C[te_c].copy()
    Ct["p_c"] = mc.predict_proba(Ct[cols_c])[:, 1]
    Pt = P[te_p].copy()
    Pt["p_p"] = mp.predict_proba(Pt[cols_p])[:, 1]
    maxp = Pt.groupby(["_t", "cliente_id"])["p_p"].max()
    Ct["p_max_ponto"] = [maxp.get((t, c), 0.0) for t, c in zip(Ct["_t"], Ct.index)]
    Ct["p_final"] = Ct[["p_c", "p_max_ponto"]].max(axis=1)
    info_agg = metricas(Ct["_y"].to_numpy(), Ct["p_final"].to_numpy())
    Ct["faixa"] = [faixa_de(s) for s in score_de(Ct["p_final"], base_c)]
    taxa_faixa = Ct.groupby("faixa")["_y"].agg(["size", "sum", "mean"])
    # Rótulo por tipo no holdout (cancelamento total x parcial)
    print(f"  [agregado] AUC={info_agg['roc_auc']} AP={info_agg['average_precision']}")

    # ---------------------------------------------------------- scoring no corte
    print("Scoring no corte…")
    emp = D.empresas
    ativos_cli = emp.index[emp["Status do Contrato"].eq("Ativa")]
    pend = D.req[~D.req["Etapa"].eq("Finalizado")]
    pts_pend = set(D.req_pts[~D.req_pts["Etapa"].eq("Finalizado")]["ponto_id"])
    pts_ativos = D.pontos.index[
        D.pontos["cliente_id"].isin(ativos_cli) & D.pontos["Ponto Ativo"].eq("sim") & ~D.pontos.index.isin(pts_pend)
    ]
    fp, fc = snapshot(T_SCORE, D, pts_ativos)
    sem_ponto = ativos_cli.difference(fc.index)
    if len(sem_ponto):
        print(f"  aviso: {len(sem_ponto)} clientes ativos sem pontos ativos elegíveis: {list(sem_ponto)}")
    fc = fc.loc[fc.index.intersection(ativos_cli)]

    fp["prob"] = mdl_p.predict_proba(fp[cols_p])[:, 1]
    fc["prob_modelo_cliente"] = mdl_c.predict_proba(fc[cols_c])[:, 1]
    fc["prob_max_ponto"] = fp.groupby("cliente_id")["prob"].max().reindex(fc.index).fillna(0)
    fc["prob"] = fc[["prob_modelo_cliente", "prob_max_ponto"]].max(axis=1)
    fc["origem_score"] = np.where(fc["prob_max_ponto"] > fc["prob_modelo_cliente"], "ponto", "cliente")
    fc["score"] = score_de(fc["prob"], base_c)
    fp["score"] = score_de(fp["prob"], base_p)
    fc["faixa"] = fc["score"].map(faixa_de)
    fp["faixa"] = fp["score"].map(faixa_de)

    cb_c = contribuicoes(mdl_c, fc[cols_c], fc[cols_c].median())
    cb_p = contribuicoes(mdl_p, fp[cols_p], fp[cols_p].median())
    cenarios = simular_cenarios(mdl_c, mdl_p, fc, fp, cols_c, cols_p, base_c)

    # Evidências auxiliares no corte
    abertos = D.inc[D.inc["aberto_no_corte"].fillna(False).astype(bool) & D.inc["ponto_id"].isin(pts_ativos)]
    pts = D.pontos
    setores = ["SLA - Suporte Técnico", "SLA - NOC", "SLA - I&M Manutenção"]
    consumo = pts.loc[pts_ativos, setores].sum(axis=1)
    pct_sla = consumo / pts.loc[pts_ativos, "SLA (Em minutos)"]
    lim_sla = pct_sla.quantile(0.90)
    radar = radar_proativo(D, pts_ativos)
    inv_last = D.inv[D.inv["emissao"] < T_SCORE].sort_values("emissao").groupby("cliente_id").tail(1).set_index("cliente_id")

    clientes_json = []
    for cid, c in fc.sort_values("score", ascending=False).iterrows():
        e = emp.loc[cid]
        meus = fp[fp["cliente_id"] == cid].sort_values("score", ascending=False)
        ab = abertos[abertos["cliente_id"] == cid]
        lista_ab = [
            {
                "eventid": int(r.eventid),
                "name": r.name,
                "severity": int(r.severity),
                "ponto": pts.loc[r.ponto_id, "Nome do Ponto"],
                "ponto_id": int(r.ponto_id),
                "inicio": r.ts_inicio,
                "duracao_min": float(r.duracao_min),
            }
            for r in ab.itertuples()
        ]
        sla_setor = None
        cand = pct_sla[pct_sla.index.isin(meus.index)]
        if len(cand) and cand.max() >= lim_sla:
            pid = cand.idxmax()
            vals = pts.loc[pid, setores]
            sla_setor = {
                "ponto": pts.loc[pid, "Nome do Ponto"],
                "consumo_min": float(consumo[pid]),
                "pct": float(100 * cand.max()),
                "sla_min": int(pts.loc[pid, "SLA (Em minutos)"]),
                "setor": vals.idxmax().replace("SLA - ", ""),
            }
        pedidos = [
            {"tipo": r["tipo"], "criado": r["criado"], "etapa": r["Etapa"], "categoria": r["categoria"]}
            for _, r in pend[pend["cliente_id"] == cid].iterrows()
        ]
        top_tec = meus.sort_values(["z_sev5_90d", "z_incidentes_90d"], ascending=False)
        top_tec = [pts.loc[i, "Nome do Ponto"].split(" - ")[-1] for i in top_tec.index[:3] if top_tec.loc[i, "z_incidentes_90d"] > 0]
        extra = {
            "abertos": lista_ab,
            "sla_setor": sla_setor,
            "pedidos": pedidos,
            "segmento": e["Segmento da Empresa"],
            "vig_fim": inv_last["vig_fim"].get(cid),
            "top_pontos_tecnicos": top_tec,
            "radar": radar.get(int(cid), []),
        }
        vf = extra["vig_fim"]
        extra["dias_vigencia"] = None if pd.isna(vf) else int((vf - CUTOFF.normalize()).days)
        extra["elevado"] = c["faixa"] != "VERDE"

        cb = (cb_p.loc[meus.index[0]] if c["origem_score"] == "ponto" and len(meus) else cb_c.loc[cid]).to_dict()
        sinais = {
            "tecnico": bool(c["z_incidentes_90d"] > 0 or lista_ab or sla_setor),
            "financeiro": bool(c["f_titulos_atraso"] > 0 or c["f_quebra_pontualidade"] >= 5 or c["f_atraso_vs_segmento"] >= 7),
            "relacionamento": bool(
                c["s_repetidos_90d"] + c["s_sla_violado_90d"] + c["s_visita_sem_resolucao_90d"] + c["s_feedback_neg_90d"] + c["s_abertos_fora_prazo"] > 0
            ),
            "vigencia_proxima": bool(c["c_vigencia_ate_90d"]),
            "pedido_previo": bool(c["c_pedidos_previos"] > 0),
        }
        perfil, relevantes, agravante = classificar_perfil(cb, sinais, c["faixa"] != "VERDE")
        agr_txt = []
        if sinais["vigencia_proxima"]:
            agr_txt.append(f"vigência do contrato termina em {extra['dias_vigencia']} dias ({fdata(vf)})")
        if sinais["pedido_previo"]:
            agr_txt.append(f"{int(c['c_pedidos_previos'])} pedido(s) de cancelamento anterior(es)")
        ev = evidencias_cliente(c, meus, extra)
        if not ev:
            ev.append(
                {
                    "fonte": "Zabbix + Bitrix24 + Omie",
                    "grupo": "contexto",
                    "texto": "Sem incidentes, chamados críticos ou títulos em atraso nos últimos 90 dias.",
                }
            )
        ordem = {g: i for i, g in enumerate(sorted(GRUPOS, key=lambda g: -cb[g]))}
        ev.sort(key=lambda x: ordem[x["grupo"]])

        pontos_json = []
        for pid, r in meus.iterrows():
            pcb = cb_p.loc[pid]
            fontes = [g for g in ("tecnico", "financeiro", "relacionamento") if pcb[g] >= RELEVANCIA_LOGIT]
            pontos_json.append(
                {
                    "id": int(pid),
                    "nome": pts.loc[pid, "Nome do Ponto"],
                    "etiqueta": pts.loc[pid, "Etiqueta"],
                    "municipio": pts.loc[pid, "Município do Ponto"],
                    "sla_min": int(pts.loc[pid, "SLA (Em minutos)"]),
                    "score": r["score"],
                    "faixa": r["faixa"],
                    "probabilidade_90d": r["prob"],
                    "fontes_relevantes": [PERFIL_NOME[g] for g in fontes],
                    "contribuicoes": {g: pcb[g] for g in GRUPOS},
                    "incidentes_abertos": int(r["z_incidentes_abertos"]),
                    "chamados_abertos": int(r["s_abertos"]),
                    "consumo_sla_setor_min": {
                        s.replace("SLA - ", ""): float(pts.loc[pid, s]) for s in setores
                    },
                    "sem_eventos_zabbix": bool(r["z_sem_eventos_hist"]),
                    "metricas": janelas(r, METR_PONTO),
                }
            )

        acoes = playbook(perfil, relevantes, c["faixa"], c, extra)
        item = {
            "id": int(cid),
            "nome": e["Nome da empresa"],
            "razao_social": e["Razão Social"],
            "cnpj": e["CNPJ"],
            "segmento": e["Segmento da Empresa"],
            "empresa_contrato": e["Empresa do Contrato"],
            "area_atuacao": e["Área de atuação Empresa"],
            "sla_base": e["SLA Base"],
            "municipio": e["Município"],
            "uf": e["UF"],
            "n_pontos_ativos": int(c["c_n_pontos"]),
            "valor_mensal": c["c_valor_mensal"],
            "vigencia_fim": None if pd.isna(extra["vig_fim"]) else extra["vig_fim"].date().isoformat(),
            "dias_para_vigencia_fim": extra["dias_vigencia"],
            "vigencia_status": (
                "sem_dado" if extra["dias_vigencia"] is None
                else "vencida_em_prorrogacao" if extra["dias_vigencia"] < 0
                else "a_vencer_90d" if extra["dias_vigencia"] <= 90
                else "vigente"
            ),
            "score": c["score"],
            "faixa": c["faixa"],
            "probabilidade_90d": c["prob"],
            "probabilidade_modelo_cliente": c["prob_modelo_cliente"],
            "probabilidade_max_ponto": c["prob_max_ponto"],
            "origem_score": c["origem_score"],
            "perfil": PERFIL_NOME[perfil],
            "fontes_relevantes": [PERFIL_NOME[g] for g in relevantes],
            "agravantes": agr_txt,
            "contribuicoes": {g: cb[g] for g in GRUPOS},
            "cancelamento_em_andamento": bool(pedidos),
            "pontos_em_risco": int((meus["faixa"].isin(["VERMELHO", "VERMELHO CRÍTICO"])).sum()),
            "metricas": {
                **{
                    k: {**v, **{n: c[f"{b}_{k[:-1]}d"] for n, b in METR_FIN.items()}}
                    for k, v in janelas(c, METR_PONTO).items()
                },
            },
            "financeiro": {
                "titulos_atrasados": int(c["f_titulos_atraso"]),
                "valor_atrasado": c["f_valor_atraso"],
                "maior_atraso_dias": int(c["f_max_dias_atraso"]),
                "atraso_medio_historico_dias": c["f_atraso_medio_base"],
                "mediana_atraso_segmento_dias": c["f_mediana_segmento"],
                "quebra_pontualidade_dias": c["f_quebra_pontualidade"],
            },
            "incidentes_abertos": lista_ab,
            "chamados_abertos": int(c["s_abertos"]),
            "chamados_abertos_fora_prazo": int(c["s_abertos_fora_prazo"]),
            "motivo_resumido": motivo_resumido(c, perfil, ordem, extra),
            "cenarios": cenarios[cid],
            "evidencias": ev,
            "interpretacao": interpretacao(
                perfil,
                c["faixa"],
                relevantes,
                "; ".join(agr_txt) or None,
                round(float(c["prob"]), 4),
                round(float(base_c), 4),
            ),
            "acoes": acoes,
            "pontos": pontos_json,
        }
        item["atendimento_proativo"] = bool(extra["radar"])
        item["radar_proativo"] = extra["radar"]
        mob = mobilizacao(perfil, relevantes, ordem, c["faixa"], c, extra, acoes)
        if mob:
            item["mobilizacao"] = mob
            item["dores_90d"] = dores_cliente(D, int(cid), meus.index)
            item["comunicacao"] = comunicacao(item, extra, mob)
            item["integracao_simulada"] = payload_bitrix(item, perfil, ordem)
        clientes_json.append(item)

    # ---------------------------------------------------------- resumo + saída
    dfc = pd.DataFrame(
        {
            "faixa": [x["faixa"] for x in clientes_json],
            "perfil": [x["perfil"] for x in clientes_json],
            "valor": [x["valor_mensal"] for x in clientes_json],
            "segmento": [x["segmento"] for x in clientes_json],
        }
    )
    ordem_f = [f for _, f in FAIXAS]
    resumo = {
        "clientes_ativos": len(clientes_json),
        "pontos_ativos": int(len(fp)),
        "por_faixa": {f: int((dfc["faixa"] == f).sum()) for f in ordem_f},
        "por_perfil": {p: int((dfc["perfil"] == p).sum()) for p in PERFIL_NOME.values()},
        "perfil_x_faixa": {
            p: {f: int(((dfc["perfil"] == p) & (dfc["faixa"] == f)).sum()) for f in ordem_f} for p in PERFIL_NOME.values()
        },
        "receita_mensal_por_faixa": {f: float(dfc.loc[dfc["faixa"] == f, "valor"].sum()) for f in ordem_f},
        "receita_mensal_esperada_em_risco_90d": float(sum(x["valor_mensal"] * x["probabilidade_90d"] for x in clientes_json)),
        "incidentes_abertos_no_corte": int(len(abertos)),
        "clientes_com_cancelamento_em_andamento": int(sum(x["cancelamento_em_andamento"] for x in clientes_json)),
        "pontos_com_cancelamento_em_andamento": len(pts_pend),
        "atendimento_proativo": int(sum(x["atendimento_proativo"] for x in clientes_json)),
        "atendimento_proativo_sem_atraso_omie": int(
            sum(x["atendimento_proativo"] and x["financeiro"]["titulos_atrasados"] == 0 for x in clientes_json)
        ),
        "setor_lider": {
            s_: int(sum(x.get("mobilizacao", {}).get("setor_lider") == s_ and x["faixa"] != "VERDE" for x in clientes_json))
            for s_ in SETORES
        },
    }

    def _info(i):
        return {k: v for k, v in i.items() if k != "features"} | {"n_features": len(i["features"])}

    snapshot_json = {
        "meta": {
            "data_corte": CUTOFF.isoformat(),
            "fuso": TZ,
            "gerado_em": datetime.now().astimezone().isoformat(timespec="seconds"),
            "horizonte_dias": 90,
            "fontes": ["Zabbix (eventos)", "Bitrix24 (empresas, pontos, chamados, faturamento, cancelamentos)", "Omie (clientes, contas a receber)"],
            "aviso": "Dados fictícios (LGPD). Integrações com Bitrix24/Omie/Zabbix apenas simuladas.",
            "faixas": [{"faixa": f, "score_min": lim} for lim, f in FAIXAS],
            "score": f"score = 100·lift/(lift+{SCORE_K:g}), lift = probabilidade_90d / taxa base de clientes ({base_c:.2%})",
            "relevancia_fonte_logodds": round(RELEVANCIA_LOGIT, 4),
            "modelo": {
                "cliente": _info(info_c),
                "ponto": _info(info_p),
                "agregado_holdout": info_agg,
                "agregacao": "probabilidade do cliente = max(modelo de cliente, maior probabilidade entre os pontos)",
            },
            "cenarios": {k: v[0] for k, v in CENARIOS.items()},
            "taxa_base_cliente_90d": base_c,
            "setores": [{"setor": s_, "papel": SETOR_DESC[s_]} for s_ in SETORES],
            "sla_triagem_horas": SLA_TRIAGEM_H,
            "radar_proativo": {
                "janela_dias": RADAR_DIAS,
                "regra": (
                    f"ponto com ≥{RADAR_MIN_INCIDENTES} alarmes Zabbix (ou incidente ativo no corte) e ≥1 chamado no mesmo "
                    f"ponto nos últimos {RADAR_DIAS} dias; independe do Omie"
                ),
            },
            "taxa_base_ponto_90d": base_p,
        },
        "resumo": resumo,
        "clientes": clientes_json,
    }
    APP_DATA.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(limpo(snapshot_json), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"JSON: {OUT_JSON} ({OUT_JSON.stat().st_size / 1e6:.1f} MB)")
    tl = linha_do_tempo(D, fc.index, fp)
    OUT_TIMELINE.write_text(json.dumps(limpo(tl), ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"Timeline: {OUT_TIMELINE} ({OUT_TIMELINE.stat().st_size / 1e6:.1f} MB)")

    escrever_relatorio(info_c, info_p, info_agg, taxa_faixa, resumo, clientes_json, C, P, base_c)
    print(f"Relatório: {OUT_REPORT}")


# =========================================================================== relatório


def _cel(v) -> str:
    if v is None or (not isinstance(v, (list, dict, str)) and pd.isna(v)):
        return ""
    if isinstance(v, (float, np.floating)) and float(v).is_integer():
        return str(int(v))
    return str(v)


def _md(df: pd.DataFrame) -> str:
    cols = [str(c) for c in df.columns]
    linhas = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        linhas.append("| " + " | ".join(_cel(v) for v in r.values) + " |")
    return "\n".join(linhas)


def escrever_relatorio(info_c, info_p, info_agg, taxa_faixa, resumo, clientes, C, P, base_c) -> None:
    o = []
    w = o.append
    w("# Modelo de Risco de Churn — Treino, Validação e Scoring\n")
    w(f"_Gerado em {datetime.now():%Y-%m-%d %H:%M} por `pipeline/build_risk_engine.py`._  ")
    w(f"**Data de corte:** `{CUTOFF.isoformat()}` · **Horizonte:** 90 dias · **Saída:** `app/data/risk_snapshot.json`\n")

    w("## 1. Desenho anti-vazamento\n")
    w(
        "- Snapshots mensais `t` de "
        f"{OBS_DATES[0].date()} a {OBS_DATES[-1].date()} ({len(OBS_DATES)} cortes). Features usam apenas eventos `< t`; "
        "estado de títulos, chamados e incidentes reconstruído em `t`.\n"
        "- Rótulo = pedido de cancelamento com `Criado em` ∈ [t, t+90d): toda feature de um positivo é anterior ao pedido.\n"
        "- Pontos/clientes que já tinham pedido antes de `t` saem da base daquele snapshot.\n"
        f"- Holdout temporal com purga: treino em `t + 90d ≤ {TEST_START.date()}`, teste em `t ≥ {TEST_START.date()}`.\n"
        "- Campos de snapshot sem histórico (`status_titulo`, consumo de SLA por setor, `acknowledged`) ficam fora do modelo.\n"
    )
    w("## 2. Bases de treino\n")
    tb = pd.DataFrame(
        [
            ["Cliente", info_c["n_total"], info_c["positivos_total"], f"{info_c['taxa_base']:.2%}", info_c["n_features"] if "n_features" in info_c else len(info_c["features"])],
            ["Ponto", info_p["n_total"], info_p["positivos_total"], f"{info_p['taxa_base']:.2%}", len(info_p["features"])],
        ],
        columns=["Nível", "Exemplos (cliente×mês)", "Positivos", "Taxa base 90d", "Features"],
    )
    w(_md(tb) + "\n")
    serie = C.groupby("_t")["_y"].agg(["size", "sum"]).reset_index()
    serie["_t"] = serie["_t"].dt.date
    serie.columns = ["Snapshot", "Clientes elegíveis", "Com pedido em 90d"]
    w("<details><summary>Positivos por snapshot (cliente)</summary>\n\n" + _md(serie) + "\n\n</details>\n")

    w("## 3. Validação temporal (holdout)\n")
    for nome, info in (("Cliente", info_c), ("Ponto", info_p)):
        w(f"### {nome} — escolhido: `{info['modelo']}`\n")
        w(f"Treino: {info['n_treino']} exemplos ({info['positivos_treino']} positivos) · Teste: {info['n_teste']} ({info['positivos_teste']} positivos)\n")
        rows = [[k] + [v[m] for m in ("roc_auc", "average_precision", "brier", "precisao_top10pct", "recall_top10pct", "lift_top10pct")] for k, v in info["validacao_holdout"].items()]
        w(_md(pd.DataFrame(rows, columns=["Modelo", "ROC AUC", "Avg. Precision", "Brier", "Precisão top 10%", "Recall top 10%", "Lift top 10%"])) + "\n")
        imp = info["importancia_grupos_queda_ap"]
        w("Queda de Average Precision ao neutralizar cada fonte: " + ", ".join(f"{k}: {v:+.4f}" for k, v in imp.items()) + "\n")
    w("### Score agregado do cliente (max(modelo cliente, pior ponto))\n")
    w(_md(pd.DataFrame([info_agg])) + "\n")
    tf = taxa_faixa.reindex([f for _, f in FAIXAS]).reset_index()
    tf.columns = ["Faixa", "Clientes×mês (teste)", "Com pedido em 90d", "Taxa observada"]
    tf["Taxa observada"] = tf["Taxa observada"].map(lambda x: "—" if pd.isna(x) else f"{x:.1%}")
    w("Calibração das faixas no holdout:\n\n" + _md(tf) + "\n")

    w("## 4. Scoring no corte (clientes ativos)\n")
    w(f"Clientes ativos pontuados: **{resumo['clientes_ativos']}** · pontos ativos: **{resumo['pontos_ativos']}** · "
      f"incidentes abertos no corte: {resumo['incidentes_abertos_no_corte']} · receita mensal esperada em risco (Σ valor×prob): "
      f"{brl(resumo['receita_mensal_esperada_em_risco_90d'])}\n")
    pf = pd.DataFrame(resumo["perfil_x_faixa"]).T
    pf["Total"] = pf.sum(axis=1)
    w(_md(pf.reset_index().rename(columns={"index": "Perfil"})) + "\n")
    w("### Top 20 clientes\n")
    top = pd.DataFrame(
        [
            [x["id"], x["nome"], x["segmento"], x["score"], x["faixa"], f"{x['probabilidade_90d']:.1%}", x["perfil"], ", ".join(x["fontes_relevantes"]) or "—", x["origem_score"]]
            for x in clientes[:20]
        ],
        columns=["ID", "Cliente", "Seg.", "Score", "Faixa", "Prob. 90d", "Perfil", "Fontes relevantes", "Origem"],
    )
    w(_md(top) + "\n")
    w("## 5. Regras de perfil\n")
    w(
        f"- Contribuição de cada fonte = `logit(p) − logit(p com a fonte neutralizada na mediana da base)`; relevante se ≥ ln(1,5) ≈ {RELEVANCIA_LOGIT:.3f} **e** houver sinal observado.\n"
        "- **Misto**: ≥ 2 fontes relevantes, ou 1 fonte relevante + agravante (vigência ≤ 90 dias ou pedido anterior) com contribuição de contexto relevante.\n"
        "- Só há fonte relevante em clientes com faixa ≥ AMARELO; clientes VERDE recebem a fonte dominante (intensidade baixa).\n"
        "- **Técnico / Financeiro / Relacionamento**: a única fonte relevante; sem fonte relevante, a de maior contribuição com sinal observado.\n"
        "- Financeiro compara atraso com o próprio histórico do cliente e com a mediana do segmento (B2G paga estruturalmente mais tarde que B2B).\n"
    )
    w("## 6. Mobilização multi-setor e radar proativo\n")
    w(
        f"- Todo cliente AMARELO/VERMELHO/VERMELHO CRÍTICO gera alerta para **NOC, Comercial, Projetos e Financeiro** com SLA de triagem de {SLA_TRIAGEM_H} h.\n"
        "- Setor líder: Técnico agudo (incidente ativo ou radar) → NOC; Técnico crônico → Projetos; Financeiro → Financeiro; "
        "Relacionamento e Misto → Comercial (ponto focal de retenção).\n"
        f"- Setor líder (clientes em risco): " + ", ".join(f"{k} {v}" for k, v in resumo["setor_lider"].items()) + ".\n"
        f"- Radar de atendimento proativo: ponto com ≥{RADAR_MIN_INCIDENTES} alarmes Zabbix (ou incidente ativo) e ≥1 chamado nos últimos "
        f"{RADAR_DIAS} dias. Clientes marcados: **{resumo['atendimento_proativo']}** "
        f"({resumo['atendimento_proativo_sem_atraso_omie']} sem atraso no Omie). Clientes VERDE marcados recebem alerta preventivo para NOC + Comercial.\n"
    )
    w("## 7. Limitações\n")
    w(
        "- Poucos positivos (≈ 130 pedidos em 24 meses); ~35% dos pedidos são por encerramento da unidade, pouco previsível pelos sinais operacionais.\n"
        "- A probabilidade de cliente usa `max` como limite inferior de P(algum pedido); contagens correlacionadas entre pontos não são somadas.\n"
        "- Consumo de SLA por setor é snapshot sem histórico: usado só como evidência.\n"
    )
    OUT_REPORT.write_text("\n".join(o), encoding="utf-8")


if __name__ == "__main__":
    main()

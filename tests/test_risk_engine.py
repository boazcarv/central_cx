import json
import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from pipeline import build_risk_engine as engine


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT_PATH = ROOT / "app" / "data" / "risk_snapshot.json"
MODEL_REPORT_PATH = ROOT / "reports" / "02_modelo_risco.md"
SOURCE_TO_GROUP = {
    "Técnico": "tecnico",
    "Financeiro": "financeiro",
    "Relacionamento": "relacionamento",
}


@pytest.fixture(scope="session")
def snapshot():
    return json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="session")
def trained_client_model():
    data = engine.carregar()
    frames = []
    for t in engine.OBS_DATES:
        point_features, client_features = engine.snapshot(t, data)
        _, labels = engine.rotulos(t, data, point_features, client_features)
        frames.append(client_features.assign(_label=labels))

    historical = pd.concat(frames)
    feature_columns = [column for column in historical if column != "_label"]
    labels = historical["_label"]
    model_name = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))["meta"]["modelo"]["cliente"]["modelo"]
    model = engine.candidatos()[model_name].fit(historical[feature_columns], labels)
    return model, historical[feature_columns], labels, feature_columns


def _holdout_bands():
    report = MODEL_REPORT_PATH.read_text(encoding="utf-8")
    section = report.split("Calibração das faixas no holdout:", maxsplit=1)[1]
    rows = {}
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if len(cells) != 4 or cells[0] == "Faixa" or set(cells[0]) <= {"-", ":"}:
            continue
        rows[cells[0]] = (int(cells[1]), int(cells[2]))
    return rows


def _holdout_brier(level: str, model_name: str | None = None) -> float:
    report = MODEL_REPORT_PATH.read_text(encoding="utf-8")
    if level == "agregado":
        section = report.split("### Score agregado do cliente", maxsplit=1)[1]
        section = section.split("Calibração das faixas", maxsplit=1)[0]
        rows = [line for line in section.splitlines() if line.startswith("|")]
        return float([cell.strip() for cell in rows[2].strip("|").split("|")][5])

    section = report.split(f"### {level.title()} —", maxsplit=1)[1]
    section = section.split("\n### ", maxsplit=1)[0]
    for line in section.splitlines():
        if not line.startswith("|"):
            continue
        cells = [cell.strip() for cell in line.strip("|").split("|")]
        if cells[0] == model_name:
            return float(cells[3])
    raise AssertionError(f"Brier não encontrado para {level}/{model_name}")


def test_active_customer_integrity_and_finite_scores(snapshot):
    data = engine.carregar()
    customers = snapshot["clientes"]
    active_ids = {customer["id"] for customer in customers}
    canceled_ids = set(
        data.empresas.index[data.empresas["Status do Contrato"].eq("Cancelada")].astype(int)
    )
    completed_full_cancel_ids = set(
        data.req.loc[
            data.req["completo"] & data.req["Etapa"].eq("Finalizado"), "cliente_id"
        ].dropna().astype(int)
    )

    assert len(customers) == snapshot["resumo"]["clientes_ativos"]
    assert active_ids.isdisjoint(canceled_ids)
    assert active_ids.isdisjoint(completed_full_cancel_ids)

    allowed_profiles = {"Técnico", "Financeiro", "Relacionamento", "Misto"}
    for customer in customers:
        assert customer["perfil"] in allowed_profiles
        assert math.isfinite(customer["score"])
        assert math.isfinite(customer["probabilidade_90d"])
        assert all(math.isfinite(value) for value in customer["contribuicoes"].values())

        relevant = customer["fontes_relevantes"]
        contributions = customer["contribuicoes"]
        threshold = snapshot["meta"]["relevancia_fonte_logodds"]
        assert all(contributions[SOURCE_TO_GROUP[source]] >= threshold for source in relevant)

        m90 = customer["metricas"]["90d"]
        evidence = customer["evidencias"]
        signals = {
            "tecnico": bool(
                m90["incidentes"] > 0
                or customer["incidentes_abertos"]
                or any(item["grupo"] == "tecnico" and item["fonte"] == "Bitrix24" for item in evidence)
            ),
            "financeiro": any(item["fonte"] == "Omie" for item in evidence),
            "relacionamento": bool(
                m90["chamados_repetidos"]
                + m90["chamados_sla_violado"]
                + m90["visitas_sem_resolucao"]
                + m90["feedback_negativo"]
                + customer["chamados_abertos_fora_prazo"]
            ),
            "vigencia_proxima": any(
                item.startswith("vigência do contrato termina") for item in customer["agravantes"]
            ),
            "pedido_previo": any(
                "pedido(s) de cancelamento anterior(es)" in item for item in customer["agravantes"]
            ),
        }
        expected_profile, expected_relevant, _ = engine.classificar_perfil(
            contributions, signals, customer["faixa"] != "VERDE"
        )
        assert engine.PERFIL_NOME[expected_profile] == customer["perfil"]
        assert [engine.PERFIL_NOME[group] for group in expected_relevant] == relevant


def test_holdout_metrics_and_risk_band_lift(snapshot):
    meta = snapshot["meta"]
    aggregate = meta["modelo"]["agregado_holdout"]
    for level in ("cliente", "ponto"):
        model_info = meta["modelo"][level]
        assert model_info["n_teste"] > 0
        assert model_info["positivos_teste"] > 0
        base_rate = model_info["positivos_teste"] / model_info["n_teste"]
        for metrics in model_info["validacao_holdout"].values():
            assert metrics["roc_auc"] > 0.5
            assert metrics["average_precision"] > base_rate
            assert metrics["lift_top10pct"] > 1
        assert _holdout_brier(level, model_info["modelo"]) <= base_rate * (1 - base_rate) + 0.0001

    base_rate = aggregate["positivos"] / aggregate["n"]
    assert aggregate["roc_auc"] > 0.5
    assert aggregate["average_precision"] > base_rate
    assert _holdout_brier("agregado") < base_rate * (1 - base_rate)
    assert aggregate["lift_top10pct"] > 1

    band_counts = _holdout_bands()
    expected_order = ["VERMELHO CRÍTICO", "VERMELHO", "AMARELO", "VERDE"]
    assert set(band_counts) == set(expected_order)
    rates = {}
    for band in expected_order:
        count, positives = band_counts[band]
        assert count > 0
        rates[band] = positives / count
    lifts = {band: rate / base_rate for band, rate in rates.items()}
    assert lifts["VERMELHO CRÍTICO"] > lifts["VERMELHO"] > lifts["AMARELO"] > lifts["VERDE"]
    assert lifts["VERMELHO"] > 1
    assert lifts["AMARELO"] > 1
    assert lifts["VERDE"] < 1


def test_features_exclude_events_after_snapshot_and_cancellation():
    t = pd.Timestamp("2026-04-15T12:00:00", tz=engine.TZ)
    before = t - pd.Timedelta(days=5)
    after = t + pd.Timedelta(days=1)
    point_id, client_id = 101, 9

    points = pd.DataFrame(
        {"SLA (Em minutos)": [60]},
        index=pd.Index([point_id], name="ponto_id"),
    )
    incidents = pd.DataFrame(
        {
            "ponto_id": [point_id, point_id],
            "ts_inicio": [before, after],
            "rec": [before + pd.Timedelta(hours=1), engine.FAR],
            "severity": [4, 5],
            "sla_min": [60, 60],
        }
    )
    tickets = pd.DataFrame(
        {
            "ponto_id": [point_id, point_id],
            "criado": [before, after],
            "fech_eff": [before + pd.Timedelta(hours=1), engine.FAR],
            "prazo": [before, after],
            "repetido": [True, True],
            "tecnico": [True, True],
            "visita_falha": [False, False],
            "visita": [False, False],
            "fb_neg": [False, False],
        }
    )
    req = pd.DataFrame(
        {"cliente_id": [client_id], "criado": [after], "completo": [False]}
    )
    req_points = pd.DataFrame(
        {"cliente_id": [client_id], "ponto_id": [point_id], "criado": [after]}
    )
    data = SimpleNamespace(
        pontos=points,
        inc=incidents,
        tk=tickets,
        req=req,
        req_pts=req_points,
        tit=pd.DataFrame(
            {
                "cliente_id": [client_id, client_id],
                "emissao": [before, after],
                "venc": [before, after],
                "pag_eff": [engine.FAR, engine.FAR],
                "pag": pd.Series(
                    [pd.NaT, pd.NaT],
                    dtype=f"datetime64[ns, {engine.TZ}]",
                ),
                "valor": [100.0, 999.0],
                "segmento": ["B2B", "B2B"],
            }
        ),
        empresas=pd.DataFrame(
            {
                "Segmento da Empresa": ["B2B"],
                "Empresa do Contrato": ["EVOS"],
                "SLA Base": ["24h"],
                "Criado em": [t - pd.Timedelta(days=365)],
            },
            index=pd.Index([client_id], name="cliente_id"),
        ),
        inv=pd.DataFrame(
            {
                "cliente_id": [client_id, client_id],
                "emissao": [before, after],
                "vig_fim": [t + pd.Timedelta(days=120), t + pd.Timedelta(days=400)],
                "valor": [100.0, 999.0],
            }
        ),
    )

    point_features = engine.feat_pontos(t, data, pd.Index([point_id]))
    financial_features = engine.feat_financeiro(t, data, pd.Index([client_id]))
    context_features = engine.feat_contexto(
        t, data, pd.Index([client_id]), pd.Series([1], index=[client_id])
    )
    client_features = pd.DataFrame(index=pd.Index([client_id]))
    point_labels, client_labels = engine.rotulos(t, data, point_features, client_features)

    assert point_features.loc[point_id, "z_incidentes_30d"] == 1
    assert point_features.loc[point_id, "z_sev5_30d"] == 0
    assert point_features.loc[point_id, "s_chamados_30d"] == 1
    assert point_features.loc[point_id, "s_repetidos_30d"] == 1
    assert financial_features.loc[client_id, "f_titulos_atraso"] == 1
    assert financial_features.loc[client_id, "f_valor_atraso"] == 100
    assert context_features.loc[client_id, "c_valor_mensal"] == 100
    assert context_features.loc[client_id, "c_pedidos_previos"] == 0
    assert point_labels.loc[point_id] == 1
    assert client_labels.loc[client_id] == 1


def test_synthetic_extremes_are_scored_and_classified(trained_client_model):
    model, historical, labels, feature_columns = trained_client_model
    reference = historical.median()
    base_rate = float(labels.mean())

    bomb = reference.copy()
    bomb_signals = {
        "z_incidentes_30d": 10,
        "z_incidentes_60d": 15,
        "z_incidentes_90d": 20,
        "z_incidentes_abertos": 5,
        "z_max_indisp_ponto_90d": 2000,
        "z_aberto_max_min": 500,
        "s_sla_violado_90d": 8,
        "s_sla_violado_60d": 5,
        "s_repetidos_90d": 4,
        "s_chamados_por_ponto_90d": 8,
        "s_chamados_90d": 8,
        "s_chamados_60d": 5,
        "f_titulos_atraso": 5,
        "f_titulos_atraso_15d": 5,
        "f_max_dias_atraso": 60,
        "f_valor_atraso_rel": 1.5,
        "f_valor_atraso": 10000,
    }
    for feature, value in bomb_signals.items():
        bomb[feature] = value
    bomb_frame = pd.DataFrame([bomb], columns=feature_columns)
    bomb_probability = float(model.predict_proba(bomb_frame)[0, 1])
    bomb_score = float(engine.score_de(np.array([bomb_probability]), base_rate)[0])
    bomb_contributions = engine.contribuicoes(
        model, bomb_frame, reference
    ).iloc[0].to_dict()
    bomb_profile, _, _ = engine.classificar_perfil(
        bomb_contributions,
        {
            "tecnico": True,
            "financeiro": True,
            "relacionamento": True,
            "vigencia_proxima": False,
            "pedido_previo": False,
        },
        elevado=bomb_score >= 35,
    )

    perfect = pd.Series(0.0, index=feature_columns)
    perfect["c_n_pontos"] = 1
    perfect["c_tempo_casa_anos"] = 2
    perfect["c_sla_base_h"] = 24
    perfect_frame = pd.DataFrame([perfect], columns=feature_columns)
    perfect_probability = float(model.predict_proba(perfect_frame)[0, 1])
    perfect_score = float(engine.score_de(np.array([perfect_probability]), base_rate)[0])

    assert bomb_probability > perfect_probability
    assert engine.faixa_de(bomb_score) == "VERMELHO CRÍTICO"
    assert bomb_profile == "misto"
    assert engine.faixa_de(perfect_score) == "VERDE"


def test_explanation_numbers_match_customer_json_metrics(snapshot):
    for customer in snapshot["clientes"]:
        metrics = customer["metricas"]
        m30, m90 = metrics["30d"], metrics["90d"]
        points_with_incidents = sum(
            point["metricas"]["30d"]["incidentes"] > 0 for point in customer["pontos"]
        )
        interpretation = customer["interpretacao"]
        assert engine.pct(customer["probabilidade_90d"]) in interpretation
        assert engine.pct(snapshot["meta"]["taxa_base_cliente_90d"]) in interpretation

        for evidence in customer["evidencias"]:
            text = evidence["texto"]
            if evidence["fonte"] == "Zabbix":
                if "incidentes nos últimos 90 dias" in text:
                    assert f"{m90['incidentes']} incidentes nos últimos 90 dias" in text
                    assert f"({m90['incidentes_sev5']} de indisponibilidade/sev. 5)" in text
                    assert engine.horas(m90["indisponibilidade_min"]) in text
                    assert f"{points_with_incidents} de {customer['n_pontos_ativos']} ponto(s) com falha em 30 dias" in text
                if "duração acima do SLA" in text:
                    assert f"{m90['estouros_sla_tecnico']} incidente(s)" in text
                if "Incidente ATIVO no corte" in text:
                    incident = next(
                        item for item in customer["incidentes_abertos"]
                        if item["name"] in text
                    )
                    assert f"sev. {incident['severity']}" in text
                    assert engine.horas(incident["duracao_min"]) in text

            if evidence["fonte"] == "Bitrix24":
                if "chamado(s) em 90 dias" in text:
                    assert f"{m90['chamados']} chamado(s) em 90 dias ({m90['chamados_tecnicos']} técnico(s))" in text
                    if m90["chamados_repetidos"]:
                        assert f"{m90['chamados_repetidos']} reincidente(s) \"(Negócio repetido)\"" in text
                    if m90["chamados_sla_violado"]:
                        assert f"{m90['chamados_sla_violado']} com SLA de atendimento descumprido" in text
                    if m90["visitas_sem_resolucao"]:
                        assert f"{m90['visitas_sem_resolucao']} visita(s) técnica(s) sem resolução" in text
                    if m90["feedback_negativo"]:
                        assert f"{m90['feedback_negativo']} feedback(s) negativo(s) de visita" in text
                if "ainda aberto(s) no corte" in text:
                    assert (
                        f"{customer['chamados_abertos']} chamado(s) ainda aberto(s) no corte, "
                        f"{customer['chamados_abertos_fora_prazo']} já fora do prazo de SLA"
                    ) in text
                if "Consumo acumulado de SLA por setor" in text:
                    point = next(point for point in customer["pontos"] if point["nome"] in text)
                    consumption = sum(point["consumo_sla_setor_min"].values())
                    sector = max(point["consumo_sla_setor_min"], key=point["consumo_sla_setor_min"].get)
                    assert f"{engine.num(consumption, 0)} min" in text
                    assert f"o SLA de {point['sla_min']} min" in text
                    assert f"maior setor: {sector}" in text

            if evidence["fonte"] == "Omie":
                finance = customer["financeiro"]
                if "título(s) ATRASADO(s) no corte" in text:
                    assert f"{finance['titulos_atrasados']} título(s) ATRASADO(s) no corte" in text
                    assert engine.brl(finance["valor_atrasado"]) in text
                    assert f"maior atraso: {finance['maior_atraso_dias']} dias" in text
                if "Quebra de pontualidade" in text:
                    assert f"{m90['atraso_medio_pagamento_dias']:.0f} dias" in text
                    assert f"{finance['atraso_medio_historico_dias']:.0f} dias" in text
                    assert f"mediana do segmento {customer['segmento']}: " in text
                    assert f"{finance['mediana_atraso_segmento_dias']:.0f} dias" in text

        assert isinstance(m30["incidentes"], int)

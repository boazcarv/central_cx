"""Experimental ML challenger inference and SHAP explanation helpers."""
from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
MODEL_PATH = Path(__import__('os').getenv('MODEL_PATH', str(HERE / 'models' / 'logistic_challenger.joblib')))
METADATA_PATH = Path(__import__('os').getenv('MODEL_METADATA_PATH', str(HERE / 'model_metadata.json')))

FEATURE_LABELS = {
    'outages30': 'Eventos de rede · 30 dias', 'outages60': 'Eventos de rede · 60 dias', 'outages90': 'Eventos de rede · 90 dias',
    'severe30': 'Eventos severos · 30 dias', 'severe60': 'Eventos severos · 60 dias', 'severe90': 'Eventos severos · 90 dias',
    'critical90': 'Eventos críticos · 90 dias',
    'downtime_minutes30': 'Minutos indisponíveis · 30 dias', 'downtime_minutes60': 'Minutos indisponíveis · 60 dias', 'downtime_minutes90': 'Minutos indisponíveis · 90 dias',
    'affected_points30': 'Pontos afetados · 30 dias', 'affected_points60': 'Pontos afetados · 60 dias', 'affected_points90': 'Pontos afetados · 90 dias',
    'affected_points_pct30': '% de pontos afetados · 30 dias', 'affected_points_pct60': '% de pontos afetados · 60 dias', 'affected_points_pct90': '% de pontos afetados · 90 dias',
    'tickets30': 'Chamados · 30 dias', 'tickets60': 'Chamados · 60 dias', 'tickets90': 'Chamados · 90 dias',
    'repeated30': 'Chamados repetidos · 30 dias', 'repeated60': 'Chamados repetidos · 60 dias', 'repeated90': 'Chamados repetidos · 90 dias',
    'open_tickets': 'Chamados abertos', 'sla_breaches30': 'Descumprimentos de SLA · 30 dias',
    'sla_breaches60': 'Descumprimentos de SLA · 60 dias', 'sla_breaches90': 'Descumprimentos de SLA · 90 dias',
    'avg_resolution_hours30': 'Resolução média · 30 dias', 'avg_resolution_hours60': 'Resolução média · 60 dias', 'avg_resolution_hours90': 'Resolução média · 90 dias',
    'overdue_count': 'Títulos vencidos em aberto', 'late_paid30': 'Pagamentos em atraso · 30 dias', 'late_paid60': 'Pagamentos em atraso · 60 dias', 'late_paid90': 'Pagamentos em atraso · 90 dias',
    'overdue_days_max': 'Maior atraso em dias', 'overdue_amount': 'Valor vencido', 'point_cancel_history': 'Histórico de cancelamento de pontos',
    'active_points': 'Pontos ativos', 'company_tenure_days': 'Tempo de relacionamento', 'public_contract': 'Contrato público', 'b2g_segment': 'Segmento B2G',
    'outages_per_point10': 'Eventos por 10 pontos', 'severe_per_point10': 'Eventos severos por 10 pontos',
    'tickets_per_point10': 'Chamados por 10 pontos', 'repeat_share': 'Proporção de chamados repetidos',
    'sla_breach_share': 'Proporção fora do SLA', 'trend_outages30_vs_prev30': 'Tendência de rede', 'trend_tickets30_vs_prev30': 'Tendência de chamados',
}


def _load_artifact() -> dict[str, Any] | None:
    if not MODEL_PATH.is_file():
        return None
    return joblib.load(MODEL_PATH)


ARTIFACT = _load_artifact()
MODEL_MTIME = MODEL_PATH.stat().st_mtime_ns if MODEL_PATH.exists() else None


def _refresh_artifact() -> None:
    global ARTIFACT, MODEL_MTIME
    current = MODEL_PATH.stat().st_mtime_ns if MODEL_PATH.exists() else None
    if current != MODEL_MTIME:
        ARTIFACT = _load_artifact()
        MODEL_MTIME = current


def available() -> bool:
    _refresh_artifact()
    return ARTIFACT is not None


def get_metadata() -> dict[str, Any]:
    _refresh_artifact()
    if METADATA_PATH.is_file():
        return json.loads(METADATA_PATH.read_text(encoding='utf-8'))
    return ARTIFACT.get('metadata', {}) if ARTIFACT else {}


def _category(feature: str) -> str:
    if feature.startswith(('outages', 'severe', 'critical', 'downtime', 'affected_points')) or 'trend_outages' in feature or 'per_point' in feature and 'ticket' not in feature:
        return 'Rede'
    if feature.startswith(('tickets', 'repeated', 'open_tickets', 'sla_', 'avg_resolution')) or 'trend_tickets' in feature:
        return 'Suporte'
    if feature.startswith(('overdue', 'late_paid')):
        return 'Financeiro'
    if feature == 'point_cancel_history':
        return 'Histórico'
    return 'Contexto'


def score_client(client: dict[str, Any]) -> dict[str, Any] | None:
    _refresh_artifact()
    if ARTIFACT is None:
        return None
    features = ARTIFACT['features']
    row = {key: client.get('features', {}).get(key, 0) for key in features}
    frame = pd.DataFrame([row], columns=features)
    pipeline = ARTIFACT['pipeline']
    raw_margin = float(pipeline.decision_function(frame)[0])
    transformed = pipeline[:-1].transform(frame)
    shap_values = ARTIFACT['explainer'].shap_values(transformed)
    if isinstance(shap_values, list):
        shap_values = shap_values[-1]
    shap_values = np.asarray(shap_values)
    if shap_values.ndim == 3:
        shap_values = shap_values[:, :, -1]
    values = shap_values[0]
    items = []
    for key, contribution in zip(features, values):
        items.append({
            'feature': key,
            'label': FEATURE_LABELS.get(key, key),
            'categoria': _category(key),
            'valor': row[key],
            'contribuicao_log_odds': round(float(contribution), 4),
            'direcao': 'eleva o índice do modelo' if contribution > 0 else 'reduz o índice do modelo',
        })
    items.sort(key=lambda item: abs(item['contribuicao_log_odds']), reverse=True)
    return {
        'margem_logit': round(raw_margin, 3),
        'top_fatores_shap': items[:5],
        'status': 'challenger experimental; não calibrado; não usado para faixa/playbook nem ação automática',
    }

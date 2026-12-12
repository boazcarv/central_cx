"""Train and time-backtest the logistic-regression challenger on historical snapshots."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURES = [
    # Deliberately compact set: fewer correlated variables for the small positive class.
    'outages_per_point10', 'severe_per_point10', 'affected_points_pct90', 'downtime_minutes90',
    'trend_outages30_vs_prev30', 'tickets_per_point10', 'repeated90', 'sla_breach_share',
    'avg_resolution_hours90', 'overdue_count', 'overdue_days_max', 'late_paid90',
    'point_cancel_history', 'company_tenure_days', 'public_contract', 'b2g_segment',
]
TARGET = 'label_cancel_90d'


def precision_recall_at_k(frame: pd.DataFrame, score_col: str, k: int = 10) -> dict:
    precisions, recalls, rows, by_cut = [], [], 0, []
    for snapshot_date, group in frame.groupby('snapshot_date'):
        positives = int(group[TARGET].sum())
        if positives == 0:
            continue
        top = group.nlargest(min(k, len(group)), score_col)
        hits = int(top[TARGET].sum())
        precision, recall = hits / k, hits / positives
        precisions.append(precision)
        recalls.append(recall)
        rows += len(group)
        by_cut.append({
            'snapshot_date': str(pd.Timestamp(snapshot_date).date()),
            'clientes': int(len(group)), 'cancelamentos_90d': positives, 'hits_top_10': hits,
            f'precision_at_{k}': round(precision, 4), f'recall_at_{k}': round(recall, 4),
        })
    return {
        f'precision_at_{k}_mean_per_cut': round(float(np.mean(precisions)), 4) if precisions else None,
        f'recall_at_{k}_mean_per_cut': round(float(np.mean(recalls)), 4) if recalls else None,
        'cuts_with_positive': len(precisions),
        'rows_in_scored_cuts': rows,
        'by_cut': by_cut,
    }


def evaluate(frame: pd.DataFrame, score_col: str, probability: bool = False) -> dict:
    y = frame[TARGET].astype(int).to_numpy()
    score = frame[score_col].astype(float).to_numpy()
    result = {
        'average_precision': round(float(average_precision_score(y, score)), 4),
        **precision_recall_at_k(frame, score_col, 10),
    }
    if len(np.unique(y)) == 2:
        result['roc_auc'] = round(float(roc_auc_score(y, score)), 4)
    if probability:
        result['brier_uncalibrated'] = round(float(brier_score_loss(y, score)), 4)
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=Path(__file__).with_name('training_snapshots.csv'))
    parser.add_argument('--model-dir', type=Path, default=Path(__file__).with_name('models'))
    parser.add_argument('--metadata', type=Path, default=Path(__file__).with_name('model_metadata.json'))
    args = parser.parse_args()

    data = pd.read_csv(args.input)
    missing = [c for c in [*FEATURES, TARGET, 'snapshot_date', 'rule_score'] if c not in data.columns]
    if missing:
        raise ValueError(f'Colunas ausentes nos snapshots: {missing}')
    data['snapshot_date'] = pd.to_datetime(data['snapshot_date'])
    if 'data_cutoff' in data.columns and data['data_cutoff'].notna().any():
        data_cutoff = str(pd.to_datetime(data['data_cutoff'], errors='raise').max().date())
    else:
        data_cutoff = '2026-08-31'  # compatibility with the original fictional benchmark export
    origins = sorted(data['data_origin'].dropna().astype(str).unique().tolist()) if 'data_origin' in data.columns else ['fictitious_csv']
    if len(origins) != 1:
        raise ValueError('Treinamento exige snapshots de uma única origem declarada.')
    data_origin = origins[0]

    # Temporal holdout: train through 2025-09; the 90-day label window ends before
    # the first test snapshot at 2025-12-01. No random row split is used.
    train = data[data['snapshot_date'] <= '2025-09-01'].copy()
    test = data[data['snapshot_date'] >= '2025-12-01'].copy()
    if train[TARGET].nunique() < 2 or test[TARGET].nunique() < 2:
        raise ValueError('Não há classes positivas e negativas suficientes no corte temporal.')

    model = Pipeline([
        ('imputer', SimpleImputer(strategy='median', keep_empty_features=True)),
        ('scaler', StandardScaler()),
        ('classifier', LogisticRegression(
            solver='liblinear', class_weight='balanced', C=0.25, max_iter=2000, random_state=42,
        )),
    ])
    model.fit(train[FEATURES], train[TARGET].astype(int))
    model_scores = model.predict_proba(test[FEATURES])[:, 1]
    scored = test[['snapshot_date', TARGET, 'rule_score']].copy()
    scored['model_score_raw'] = model_scores

    model_metrics = evaluate(scored, 'model_score_raw', probability=True)
    rule_metrics = evaluate(scored, 'rule_score')
    # Coefficient direction is useful for sanity checks; final explanations use SHAP values.
    classifier = model.named_steps['classifier']
    coefficients = sorted(
        [{'feature': name, 'coefficient': float(value)} for name, value in zip(FEATURES, classifier.coef_[0])],
        key=lambda item: abs(item['coefficient']), reverse=True,
    )

    # Small background sample keeps explanations fast and deterministic.
    preprocessor = Pipeline([('imputer', model.named_steps['imputer']), ('scaler', model.named_steps['scaler'])])
    background_source = train[FEATURES].sample(n=min(200, len(train)), random_state=42)
    background_scaled = preprocessor.transform(background_source)
    masker = shap.maskers.Independent(background_scaled, max_samples=len(background_scaled))
    explainer = shap.LinearExplainer(classifier, masker)
    test_scaled = preprocessor.transform(test[FEATURES].head(100))
    sample_shap = explainer.shap_values(test_scaled)
    if isinstance(sample_shap, list):
        sample_shap = sample_shap[-1]
    if np.asarray(sample_shap).ndim == 3:
        sample_shap = np.asarray(sample_shap)[:, :, -1]
    mean_abs_shap = np.abs(np.asarray(sample_shap)).mean(axis=0)
    shap_importance = sorted(
        [{'feature': name, 'mean_abs_shap_log_odds': float(value)} for name, value in zip(FEATURES, mean_abs_shap)],
        key=lambda item: item['mean_abs_shap_log_odds'], reverse=True,
    )

    metadata = {
        'model_name': 'Regressão logística regularizada',
        'status': 'challenger_experimental_nao_ativado',
        'target': 'pedido de cancelamento completo nos próximos 90 dias',
        'cutoff_data': data_cutoff,
        'data_origin': data_origin,
        'training_snapshots': sorted(train['snapshot_date'].dt.strftime('%Y-%m-%d').unique().tolist()),
        'test_snapshots': sorted(test['snapshot_date'].dt.strftime('%Y-%m-%d').unique().tolist()),
        'train_rows': int(len(train)), 'train_positives': int(train[TARGET].sum()),
        'test_rows': int(len(test)), 'test_positives': int(test[TARGET].sum()),
        'features': FEATURES,
        'evaluation': {
            'method': 'holdout cronológico; janela de rótulo de 90 dias do último corte de treino termina antes do primeiro corte de teste; sem divisão aleatória',
            'model': model_metrics,
            'weighted_rules_baseline': rule_metrics,
        },
        'calibration': 'Não calibrado; model_score_raw é ranking exploratório, não probabilidade para decisão operacional.',
        'limitations': [
            'Base fictícia e pequena; somente 79 desfechos completos nos snapshots gerados.',
            'Uma única janela temporal de teste; métricas são exploratórias e podem variar por corte.',
            'O modelo não substitui o scorecard nem aciona ações automaticamente.',
            'Precisão/recall não demonstram eficácia causal de retenção.',
        ],
        'top_shap_features_sample_log_odds': shap_importance[:15],
        'coefficient_sanity_check': coefficients[:15],
    }

    args.model_dir.mkdir(parents=True, exist_ok=True)
    artifact = {
        'pipeline': model,
        'features': FEATURES,
        'background_scaled': background_scaled,
        'explainer': explainer,
        'metadata': metadata,
    }
    joblib.dump(artifact, args.model_dir / 'logistic_challenger.joblib')
    args.metadata.parent.mkdir(parents=True, exist_ok=True)
    args.metadata.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

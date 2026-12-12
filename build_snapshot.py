from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import json
import argparse
import os
import re
from pathlib import Path

from connectors import CsvConnector
from privacy import training_export

import numpy as np
import pandas as pd

parser = argparse.ArgumentParser(description='Gera o snapshot canônico a partir das tabelas CSV mapeadas.')
parser.add_argument('--source-dir', type=Path, required=True, help='Diretório com os CSVs de entrada')
parser.add_argument('--output', type=Path, default=Path(__file__).with_name('data.json'), help='JSON do snapshot de saída')
parser.add_argument('--training-output', type=Path, default=None, help='CSV opcional de snapshots históricos rotulados')
parser.add_argument('--as-of', default=os.getenv('SNAPSHOT_AS_OF') or '2026-08-31', help='Data de corte inclusiva (YYYY-MM-DD)')
parser.add_argument('--data-origin', choices=['fictitious_csv','external_csv','rest_api'], default='fictitious_csv')
args = parser.parse_args()
DATA = args.source_dir.resolve()
OUT = args.output.resolve()
connector = CsvConnector(DATA)
try:
    AS_OF_DATE = pd.Timestamp(args.as_of).normalize()
    if AS_OF_DATE.strftime('%Y-%m-%d') != args.as_of:
        raise ValueError('Data de corte deve estar no formato YYYY-MM-DD.')
except (TypeError, ValueError):
    parser.error('--as-of deve ser uma data válida no formato YYYY-MM-DD')
AS_OF_ISO = AS_OF_DATE.strftime('%Y-%m-%d')
AS_OF_LABEL = AS_OF_DATE.strftime('%d/%m/%Y')
CUTOFF = (AS_OF_DATE + pd.Timedelta(days=1)).tz_localize('UTC')
WINDOW = pd.Timedelta(days=90)


def parse_iso(s):
    return pd.to_datetime(s, errors='coerce', utc=True)


def parse_dmy(s):
    return pd.to_datetime(s, errors='coerce', dayfirst=True, utc=True)


def key_digits(s):
    return re.sub(r'\D', '', str(s)) if pd.notna(s) else ''


def json_safe(value):
    if pd.isna(value):
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    return value


# Load source tables; the declared origin is stored in snapshot metadata.
companies = connector.read('bitrix_empresas')
points = connector.read('bitrix_pontos')
tickets = connector.read('bitrix_chamados_suporte')
cancels = connector.read('bitrix_cancelamentos')
zabbix = connector.read('zabbix_eventos')
omie_customers = connector.read('omie_clientes')
receivables = connector.read('omie_contas_receber')
billing = connector.read('bitrix_faturamento')

# Standardize the source keys and timestamps.
companies['ID'] = pd.to_numeric(companies['ID'], errors='coerce').astype('Int64')
points['ID'] = pd.to_numeric(points['ID'], errors='coerce').astype('Int64')
points['Cliente (ID da empresa)'] = pd.to_numeric(points['Cliente (ID da empresa)'], errors='coerce').astype('Int64')
points['start_dt'] = parse_iso(points['Data Início Contrato'])
points['end_dt'] = parse_iso(points['Data Fim Contrato'])

tickets['company_id'] = pd.to_numeric(tickets['Cliente (ID da empresa)'], errors='coerce').astype('Int64')
tickets['created_dt'] = parse_iso(tickets['Data Criação do Ticket'])
tickets['closed_dt'] = parse_iso(tickets['Data de fechamento'])
tickets['sla_dt'] = parse_iso(tickets['[Suporte] - Prazo (SLA)'])
tickets['is_repeat'] = tickets['Título'].astype(str).str.contains('Negócio repetido', case=False, na=False)

cancels['company_id'] = pd.to_numeric(cancels['Cliente (ID da empresa)'], errors='coerce').astype('Int64')
cancels['created_dt'] = parse_iso(cancels['Criado em'])
cancels['is_full'] = cancels['[Cancelamento] - Tipo de cancelamento'].eq('Contrato completo')
cancels['is_point'] = cancels['[Cancelamento] - Tipo de cancelamento'].eq('Ponto(s) específico(s)')

zabbix['dt'] = pd.to_datetime(pd.to_numeric(zabbix['clock'], errors='coerce'), unit='s', utc=True, errors='coerce')
zabbix['value'] = pd.to_numeric(zabbix['value'], errors='coerce')
zabbix['severity'] = pd.to_numeric(zabbix['severity'], errors='coerce')
point_map = points[['Etiqueta', 'Cliente (ID da empresa)', 'ID', 'Nome do Ponto']].dropna(subset=['Etiqueta']).drop_duplicates('Etiqueta')
zabbix = zabbix.merge(point_map, left_on='tag_CODIGO_INTEGRACAO_PONTO_ACESSO', right_on='Etiqueta', how='left')
zabbix['company_id'] = pd.to_numeric(zabbix['Cliente (ID da empresa)'], errors='coerce').astype('Int64')
zabbix['eventid_num'] = pd.to_numeric(zabbix['eventid'], errors='coerce')
zabbix['r_eventid_num'] = pd.to_numeric(zabbix['r_eventid'], errors='coerce')
recovery_clock = zabbix[zabbix['value'] == 0].dropna(subset=['eventid_num']).drop_duplicates('eventid_num').set_index('eventid_num')['dt'].to_dict()
zabbix['recovered_dt'] = zabbix['r_eventid_num'].map(recovery_clock)
companies['created_dt'] = parse_iso(companies['Criado em'])

# Join Omie -> Bitrix by normalized CNPJ; mappings remain tenant-dependent.
omie_customers['cnpj_key'] = omie_customers['cnpj_cpf'].map(key_digits)
companies['cnpj_key'] = companies['CNPJ'].map(key_digits)
cnpj_to_company = companies.drop_duplicates('cnpj_key').set_index('cnpj_key')['ID'].to_dict()
omie_customers['company_id'] = omie_customers['cnpj_key'].map(cnpj_to_company)
omie_customers['omie_id'] = pd.to_numeric(omie_customers['codigo_cliente_omie'], errors='coerce')
omie_to_company = omie_customers.drop_duplicates('omie_id').set_index('omie_id')['company_id'].to_dict()
receivables['omie_id'] = pd.to_numeric(receivables['codigo_cliente_fornecedor'], errors='coerce')
receivables['company_id'] = receivables['omie_id'].map(omie_to_company).astype('Int64')
receivables['due_dt'] = parse_dmy(receivables['data_vencimento'])
receivables['paid_dt'] = parse_dmy(receivables['data_pagamento'])
receivables['amount'] = pd.to_numeric(receivables['valor_documento'], errors='coerce').fillna(0)

billing['company_id'] = pd.to_numeric(billing['Cliente (ID da empresa)'], errors='coerce').astype('Int64')
billing['compet_dt'] = parse_dmy(billing['Competência a Faturar'])
billing['amount'] = pd.to_numeric(billing['Valor Bruto da Nota'], errors='coerce')

# Indexed source rows keep the snapshot builder quick and make the date cut explicit.
def grouped(frame, key):
    return {int(k): v.sort_values('dt' if 'dt' in v.columns else v.columns[0]) for k, v in frame.dropna(subset=[key]).groupby(key)}

z_by = {int(k): v.sort_values('dt') for k, v in zabbix.dropna(subset=['company_id']).groupby('company_id')}
t_by = {int(k): v.sort_values('created_dt') for k, v in tickets.dropna(subset=['company_id']).groupby('company_id')}
a_by = {int(k): v.sort_values('due_dt') for k, v in receivables.dropna(subset=['company_id']).groupby('company_id')}
p_by = {int(k): v for k, v in points.dropna(subset=['Cliente (ID da empresa)']).groupby('Cliente (ID da empresa)')}
c_by = {int(k): v.sort_values('created_dt') for k, v in cancels.dropna(subset=['company_id']).groupby('company_id')}
company_rows = {int(row['ID']): row for _, row in companies.dropna(subset=['ID']).iterrows()}


def snapshot_features(company_id: int, asof: pd.Timestamp) -> dict:
    """Features computed strictly before asof, in rolling 30/60/90-day windows."""
    z = z_by.get(company_id)
    z_metrics = {}
    if z is not None:
        zstarts = z[(z['dt'] < asof) & (z['value'] == 1)].copy()
        event_end = zstarts['recovered_dt'].where(zstarts['recovered_dt'].notna() & (zstarts['recovered_dt'] < asof), asof)
        for days in [30, 60, 90]:
            start_window = asof - pd.Timedelta(days=days)
            zw = zstarts[zstarts['dt'] >= start_window]
            begin = zstarts['dt'].where(zstarts['dt'] >= start_window, start_window)
            overlap_minutes = (event_end.clip(upper=asof) - begin).dt.total_seconds() / 60
            overlaps = overlap_minutes > 0
            affected = zstarts.loc[overlaps, 'tag_CODIGO_INTEGRACAO_PONTO_ACESSO'].dropna().nunique()
            z_metrics[days] = {
                'outages': int(len(zw)),
                'severe': int((zw['severity'] >= 4).sum()),
                'critical': int((zw['severity'] >= 5).sum()),
                'downtime_minutes': round(float(overlap_minutes[overlaps].sum()), 1),
                'affected_points': int(affected),
            }
    else:
        zstarts = None
        for days in [30, 60, 90]:
            z_metrics[days] = {'outages': 0, 'severe': 0, 'critical': 0, 'downtime_minutes': 0.0, 'affected_points': 0}

    t = t_by.get(company_id)
    ticket_metrics = {}
    if t is not None:
        t_all = t[t['created_dt'] < asof]
        still_open = t_all['closed_dt'].isna() | (t_all['closed_dt'] >= asof)
        open_tickets = int(still_open.sum())
        for days in [30, 60, 90]:
            start_window = asof - pd.Timedelta(days=days)
            tw = t_all[t_all['created_dt'] >= start_window]
            sla_breach = (tw['sla_dt'].notna() & tw['closed_dt'].notna() & (tw['closed_dt'] > tw['sla_dt']) & (tw['closed_dt'] < asof)) | (tw['sla_dt'].notna() & (tw['sla_dt'] < asof) & (tw['closed_dt'].isna() | (tw['closed_dt'] >= asof)))
            completed = tw[tw['closed_dt'].notna() & (tw['closed_dt'] < asof)]
            resolution_hours = (completed['closed_dt'] - completed['created_dt']).dt.total_seconds() / 3600
            ticket_metrics[days] = {
                'tickets': int(len(tw)),
                'repeated': int(tw['is_repeat'].sum()),
                'sla_breaches': int(sla_breach.sum()),
                'avg_resolution_hours': round(float(resolution_hours.mean()), 1) if len(resolution_hours) else 0.0,
            }
    else:
        open_tickets = 0
        for days in [30, 60, 90]:
            ticket_metrics[days] = {'tickets': 0, 'repeated': 0, 'sla_breaches': 0, 'avg_resolution_hours': 0.0}

    a = a_by.get(company_id)
    if a is not None:
        due = a['due_dt']
        paid = a['paid_dt']
        unpaid_overdue = (due < asof) & (paid.isna() | (paid >= asof))
        overdue_count = int(unpaid_overdue.sum())
        max_overdue_days = float(((asof - due[unpaid_overdue]).dt.total_seconds() / 86400).max()) if overdue_count else 0.0
        overdue_amount = float(a.loc[unpaid_overdue, 'amount'].sum())
        late_paid = {}
        for days in [30, 60, 90]:
            start_window = asof - pd.Timedelta(days=days)
            late_paid[days] = int(((paid >= start_window) & (paid < asof) & (paid > due)).sum())
    else:
        overdue_count = 0
        max_overdue_days = overdue_amount = 0.0
        late_paid = {30: 0, 60: 0, 90: 0}

    p = p_by.get(company_id)
    if p is not None:
        active_points = p[(p['start_dt'].isna() | (p['start_dt'] < asof)) & (p['end_dt'].isna() | (p['end_dt'] >= asof))]
        n_points = max(1, int(len(active_points)))
    else:
        n_points = 1

    c = c_by.get(company_id)
    if c is not None:
        prior_point_cancel = int((c['is_point'] & (c['created_dt'] < asof)).sum())
    else:
        prior_point_cancel = 0

    co = company_rows.get(company_id)
    created = co.get('created_dt') if co is not None else pd.NaT
    tenure_days = max(0, int((asof - created).total_seconds() / 86400)) if pd.notna(created) else 0
    previous_30_outages = max(0, z_metrics[60]['outages'] - z_metrics[30]['outages'])
    previous_30_tickets = max(0, ticket_metrics[60]['tickets'] - ticket_metrics[30]['tickets'])

    return {
        'outages30': z_metrics[30]['outages'], 'outages60': z_metrics[60]['outages'], 'outages90': z_metrics[90]['outages'],
        'severe30': z_metrics[30]['severe'], 'severe60': z_metrics[60]['severe'], 'severe90': z_metrics[90]['severe'], 'critical90': z_metrics[90]['critical'],
        'downtime_minutes30': z_metrics[30]['downtime_minutes'], 'downtime_minutes60': z_metrics[60]['downtime_minutes'], 'downtime_minutes90': z_metrics[90]['downtime_minutes'],
        'affected_points30': min(z_metrics[30]['affected_points'], n_points), 'affected_points60': min(z_metrics[60]['affected_points'], n_points), 'affected_points90': min(z_metrics[90]['affected_points'], n_points),
        'affected_points_pct30': round(100 * min(z_metrics[30]['affected_points'], n_points) / n_points, 1), 'affected_points_pct60': round(100 * min(z_metrics[60]['affected_points'], n_points) / n_points, 1), 'affected_points_pct90': round(100 * min(z_metrics[90]['affected_points'], n_points) / n_points, 1),
        'tickets30': ticket_metrics[30]['tickets'], 'tickets60': ticket_metrics[60]['tickets'], 'tickets90': ticket_metrics[90]['tickets'],
        'repeated30': ticket_metrics[30]['repeated'], 'repeated60': ticket_metrics[60]['repeated'], 'repeated90': ticket_metrics[90]['repeated'],
        'open_tickets': open_tickets, 'sla_breaches30': ticket_metrics[30]['sla_breaches'], 'sla_breaches60': ticket_metrics[60]['sla_breaches'], 'sla_breaches90': ticket_metrics[90]['sla_breaches'],
        'avg_resolution_hours30': ticket_metrics[30]['avg_resolution_hours'], 'avg_resolution_hours60': ticket_metrics[60]['avg_resolution_hours'], 'avg_resolution_hours90': ticket_metrics[90]['avg_resolution_hours'],
        'overdue_count': overdue_count, 'late_paid30': late_paid[30], 'late_paid60': late_paid[60], 'late_paid90': late_paid[90],
        'overdue_days_max': round(max_overdue_days, 1), 'overdue_amount': round(overdue_amount, 2), 'point_cancel_history': prior_point_cancel,
        'active_points': n_points, 'company_tenure_days': tenure_days,
        'public_contract': int(str(co.get('Tipo de contrato', '') if co is not None else '').strip().lower() == 'público'),
        'b2g_segment': int(str(co.get('Segmento da Empresa', '') if co is not None else '').strip().upper() == 'B2G'),
        'outages_per_point10': round(10 * z_metrics[90]['outages'] / n_points, 3),
        'severe_per_point10': round(10 * z_metrics[90]['severe'] / n_points, 3),
        'tickets_per_point10': round(10 * ticket_metrics[90]['tickets'] / n_points, 3),
        'repeat_share': round(ticket_metrics[90]['repeated'] / max(ticket_metrics[90]['tickets'], 1), 3),
        'sla_breach_share': round(ticket_metrics[90]['sla_breaches'] / max(ticket_metrics[90]['tickets'], 1), 3),
        'trend_outages30_vs_prev30': round((z_metrics[30]['outages'] + 1) / (previous_30_outages + 1), 2),
        'trend_tickets30_vs_prev30': round((ticket_metrics[30]['tickets'] + 1) / (previous_30_tickets + 1), 2),
    }


# Build transparent, bounded heuristic component scores for the visual prototype.
def score_features(f: dict) -> dict:
    # Illustrative weighted rules aligned to the roadmap; weights are placeholders for validation.
    network = min(100, 0.40 * min(f['downtime_minutes90'] / 180, 100) + 0.35 * min(f['affected_points_pct90'], 100) + 0.25 * min(max(f['trend_outages30_vs_prev30'] - 1, 0) * 80, 100))
    support = min(100, 0.25 * min(f['tickets90'] * 3, 100) + 0.25 * min(f['repeated90'] * 20, 100) + 0.25 * min(f['sla_breaches90'] * 10, 100) + 0.25 * min(f['avg_resolution_hours90'] * 2, 100))
    finance = min(100, 0.40 * min(f['overdue_count'] * 40, 100) + 0.25 * min(f['overdue_days_max'] * 2, 100) + 0.20 * min(f['overdue_amount'] / 1000, 100) + 0.15 * min(f['late_paid90'] * 20, 100))
    history = min(100, f['point_cancel_history'] * 40)
    total = round(0.35 * network + 0.30 * support + 0.20 * finance + 0.15 * history)
    return {
        'risk_score': int(total),
        'network_score': round(network),
        'support_score': round(support),
        'finance_score': round(finance),
        'history_score': round(history),
    }


# Top rows for the list and prototype detail panels: active accounts only at the data cutoff.
active_companies = companies[companies['Status do Contrato'].eq('Ativa')].copy()
active_rows = []
for _, row in active_companies.iterrows():
    cid = int(row['ID'])
    f = snapshot_features(cid, CUTOFF)
    s = score_features(f)
    segment = str(row.get('Segmento da Empresa', ''))
    contract_type = str(row.get('Tipo de contrato', ''))
    category_scores = {
        'Rede': s['network_score'],
        'Suporte': s['support_score'],
        'Financeiro': s['finance_score'],
        'Histórico de cancelamento de ponto': s['history_score'],
    }
    primary = max(category_scores, key=category_scores.get)
    if s['risk_score'] >= 60:
        tier = 'Alto'
    elif s['risk_score'] >= 35:
        tier = 'Atenção'
    else:
        tier = 'Acompanhar'
    if primary == 'Rede':
        action = 'NOC: investigar causa-raiz no(s) ponto(s) mais afetado(s)'
        owner = 'Suporte / NOC'
    elif primary == 'Suporte':
        action = 'Designar responsável e revisar chamados repetidos e SLA'
        owner = 'Suporte'
    elif primary == 'Financeiro':
        action = 'Validar títulos vencidos e oferecer canal de negociação'
        owner = 'Financeiro'
    else:
        action = 'Revisar pontos já cancelados e montar plano de retenção'
        owner = 'Comercial + Suporte'

    factor_text = {
        'Rede': f"{f['downtime_minutes90']:.0f} min de indisponibilidade; {f['affected_points_pct90']:.0f}% dos pontos afetados; {f['outages30']} eventos nos últimos 30 dias",
        'Suporte': f"{f['repeated90']} chamados repetidos; {f['sla_breaches90']} fora do SLA; resolução média de {f['avg_resolution_hours90']:.1f} h",
        'Financeiro': f"{f['overdue_count']} título(s) em aberto; {f['overdue_days_max']:.0f} dias de atraso; R$ {f['overdue_amount']:,.0f}",
        'Histórico de cancelamento de ponto': f"{f['point_cancel_history']} pedido(s) anterior(es) de cancelamento de ponto",
    }
    reasons = [factor_text[name] for name, value in sorted(category_scores.items(), key=lambda x: x[1], reverse=True) if value > 0][:3]
    if not reasons:
        reasons = ['Sem sinal crítico observado nos últimos 90 dias']

    # Optional latest monthly billed amount from the synthetic base.
    bills = billing[(billing['company_id'] == cid) & (billing['compet_dt'] < CUTOFF)].sort_values('compet_dt')
    revenue = float(bills.iloc[-1]['amount']) if len(bills) and pd.notna(bills.iloc[-1]['amount']) else 0.0
    active_rows.append({
        'id': cid,
        'name': str(row.get('Nome Fantasia', row.get('Nome da empresa', f'Cliente {cid}'))),
        'legal_name': str(row.get('Razão Social', '')),
        'segment': segment,
        'contract_type': contract_type,
        'sector': str(row.get('Área de atuação Empresa', '')),
        'city': str(row.get('Município', '')),
        'state': str(row.get('UF', '')),
        'sla': str(row.get('SLA Base', '')),
        'risk': s['risk_score'],
        'tier': tier,
        'component_scores': {k: int(v) for k, v in category_scores.items()},
        'features': f,
        'reasons': reasons[:4],
        'action': action,
        'owner': owner,
        'monthly_revenue': round(revenue, 2),
    })

active_rows.sort(key=lambda r: (r['risk'], r['features']['outages90'] + 2*r['features']['repeated90']), reverse=True)
all_active_rows = list(active_rows)
risk_distribution = {
    'high': sum(c['tier'] == 'Alto' for c in all_active_rows),
    'medium': sum(c['tier'] == 'Atenção' for c in all_active_rows),
    'low': sum(c['tier'] == 'Acompanhar' for c in all_active_rows),
}
# Enrich the 60 highest-ranked clients with a compact timeline; the full list remains in the snapshot.
active_rows = active_rows[:60]

# Build actual synthetic-source timelines for the selected active accounts.
def client_timeline(cid: int, limit=10):
    events = []
    t = t_by.get(cid)
    if t is not None:
        tw = t[(t['created_dt'] >= CUTOFF - WINDOW) & (t['created_dt'] < CUTOFF)].sort_values('created_dt', ascending=False).head(5)
        for _, r in tw.iterrows():
            issue = str(r.get('[Suporte] - Problema', 'Chamado de suporte'))
            stage = str(r.get('Etapa', ''))
            evdate = r['created_dt']
            events.append({
                'date': evdate.strftime('%Y-%m-%d'),
                'date_label': evdate.strftime('%d/%m'),
                'source': 'Bitrix24',
                'kind': 'ticket',
                'title': issue,
                'detail': f"{stage} · {str(r.get('Título', ''))[:80]}",
                'severity': 'medium' if 'repetido' in str(r.get('Título','')).lower() else 'low',
            })
    z = z_by.get(cid)
    if z is not None:
        zw = z[(z['dt'] >= CUTOFF - WINDOW) & (z['dt'] < CUTOFF) & (z['value'] == 1)].sort_values('dt', ascending=False).head(6)
        for _, r in zw.iterrows():
            evdate = r['dt']
            host = str(r.get('host_name', 'Ponto monitorado'))
            point_name = str(r.get('Nome do Ponto', ''))
            sev = int(r['severity']) if pd.notna(r['severity']) else 0
            events.append({
                'date': evdate.strftime('%Y-%m-%d'),
                'date_label': evdate.strftime('%d/%m'),
                'source': 'Zabbix',
                'kind': 'network',
                'title': str(r.get('name', 'Evento de monitoramento')),
                'detail': point_name or host,
                'severity': 'high' if sev >= 4 else 'medium' if sev >= 3 else 'low',
            })
    a = a_by.get(cid)
    if a is not None:
        due = a['due_dt']; paid = a['paid_dt']
        late = a[(due < CUTOFF) & (paid.isna() | (paid >= CUTOFF))].sort_values('due_dt').tail(2)
        for _, r in late.iterrows():
            events.append({
                'date': r['due_dt'].strftime('%Y-%m-%d') if pd.notna(r['due_dt']) else '2026-08-31',
                'date_label': r['due_dt'].strftime('%d/%m') if pd.notna(r['due_dt']) else '31/08',
                'source': 'Omie',
                'kind': 'finance',
                'title': 'Título vencido em aberto',
                'detail': f"R$ {float(r['amount']):,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.'),
                'severity': 'high',
            })
    events.sort(key=lambda e: e['date'], reverse=True)
    return events[:limit]


for client in active_rows:
    client['timeline'] = client_timeline(client['id'])

# Source counts and actual base-level labels for the dashboard.
full_count = int(cancels['is_full'].sum())
point_count = int(cancels['is_point'].sum())
active_count = int(companies['Status do Contrato'].eq('Ativa').sum())
cancelled_count = int(companies['Status do Contrato'].eq('Cancelada').sum())
summary = {
    'as_of': AS_OF_ISO,
    'as_of_iso': AS_OF_ISO,
    'as_of_label': AS_OF_LABEL,
    'data_origin': args.data_origin,
    'active_companies': active_count,
    'cancelled_companies': cancelled_count,
    'full_cancellations': full_count,
    'point_cancellations': point_count,
    'companies_total': int(len(companies)),
    'points_total': int(len(points)),
    'tickets_total': int(len(tickets)),
    'zabbix_events_total': int(len(zabbix)),
    'invoices_total': int(len(receivables)),
    'active_point_cancel_history': int(cancels[cancels['is_point']].merge(companies[['ID','Status do Contrato']], left_on='company_id', right_on='ID', how='left').query("`Status do Contrato` == 'Ativa'")['company_id'].nunique()),
    'high_risk_demo': int(risk_distribution['high']),
    'medium_risk_demo': int(risk_distribution['medium']),
    'low_risk_demo': int(risk_distribution['low']),
}

origin_notice = {
    'fictitious_csv': 'Todos os dados desta base são fictícios. O scorecard é demonstrativo e não representa uma probabilidade calibrada.',
    'external_csv': 'Snapshot importado de CSV externo. A qualidade, semântica e autorização dos dados ainda requerem validação pelo proprietário da fonte.',
    'rest_api': 'Snapshot derivado de integrações REST configuradas. Credenciais, mapeamentos e consistência do tenant precisam de homologação; scorecard e modelo continuam experimentais.',
}[args.data_origin]
payload = {
    'summary': summary,
    'notice': f'{origin_notice} Corte inclusivo: {AS_OF_LABEL}. Features usam somente eventos anteriores ao dia seguinte ao corte.',
    'clients': all_active_rows,
    'method': {
        'risk': 'Scorecard demonstrativo com sinais de rede, suporte, financeiro e histórico de cancelamento de ponto. Não treinado para estimar probabilidade operacional.',
        'cutoff': f'{AS_OF_LABEL}; as features usam somente eventos anteriores ao dia seguinte ao corte.',
        'ingestion': f"Snapshot gerado pelo CsvConnector; origem declarada: {args.data_origin}.",
    },
}
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps(payload, ensure_ascii=False, default=json_safe), encoding='utf-8')
print(f'Wrote {OUT} ({OUT.stat().st_size:,} bytes)')
print('Summary:', json.dumps(summary, ensure_ascii=False))
print('Top clients:')
for c in active_rows[:8]:
    print(c['id'], c['name'], c['risk'], c['tier'])

if args.training_output:
    horizon = pd.Timedelta(days=90)
    snapshot_dates = []
    snapshot_date = pd.Timestamp('2024-09-01T00:00:00Z')
    while snapshot_date + horizon <= CUTOFF:
        snapshot_dates.append(snapshot_date)
        snapshot_date = snapshot_date + pd.DateOffset(months=3)

    full_cancel_dates = (
        cancels[cancels['is_full']].dropna(subset=['company_id', 'created_dt'])
        .groupby('company_id')['created_dt'].min().to_dict()
    )
    training_rows = []
    for asof in snapshot_dates:
        end = asof + horizon
        for cid, co in company_rows.items():
            created = co.get('created_dt')
            if pd.isna(created) or created >= asof:
                continue
            event_date = full_cancel_dates.get(cid)
            if event_date is not None and event_date <= asof:
                continue  # cliente já havia solicitado cancelamento completo
            label = int(event_date is not None and asof < event_date <= end)
            features = snapshot_features(cid, asof)
            score = score_features(features)
            training_rows.append({
                'snapshot_date': asof.strftime('%Y-%m-%d'),
                'data_cutoff': AS_OF_ISO,
                'data_origin': args.data_origin,
                'label_cancel_90d': label,
                'rule_score': score['risk_score'],
                **features,
            })
    training_df = training_export(pd.DataFrame(training_rows))
    args.training_output.parent.mkdir(parents=True, exist_ok=True)
    training_df.to_csv(args.training_output, index=False, encoding='utf-8-sig')
    print(f'Wrote historical snapshots {args.training_output}: {len(training_df):,} linhas, {int(training_df["label_cancel_90d"].sum()):,} positivos, {len(snapshot_dates)} cortes trimestrais.')

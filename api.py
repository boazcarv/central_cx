from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import hashlib
import hmac
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

import yaml
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from model_service import available as model_available, get_metadata as get_model_metadata, score_client as score_model_client
from llm_summary import configured as llm_configured, summarize as summarize_with_llm
from rest_connectors import connector_status
from database import connect as database_connect

HERE = Path(__file__).resolve().parent
DATA_PATH = Path(os.getenv('SNAPSHOT_PATH', str(HERE / 'data.json')))
DATA = json.loads(DATA_PATH.read_text(encoding='utf-8'))
DATA_MTIME = DATA_PATH.stat().st_mtime_ns
PLAYBOOKS = yaml.safe_load((HERE / 'playbooks.yaml').read_text(encoding='utf-8'))
DB_PATH = Path(os.getenv('DUCKDB_PATH', str(HERE / 'central_cx.duckdb')))
CLIENTS = {int(c['id']): c for c in DATA['clients']}

app = FastAPI(
    title='Central Inteligente de Experiência do Cliente',
    description='API de demonstração: risco, evidências, linha do tempo e registro de ações.',
    version='0.1.0-demo',
)
APP_ENV = os.getenv('APP_ENV', 'development').strip().lower()
API_ACCESS_KEY = os.getenv('API_ACCESS_KEY', '').strip()
if APP_ENV in {'prod', 'production'} and len(API_ACCESS_KEY) < 32:
    raise RuntimeError('APP_ENV de produção requer API_ACCESS_KEY com pelo menos 32 caracteres.')

app.add_middleware(
    CORSMiddleware,
    allow_origins=['*'],
    allow_credentials=False,
    allow_methods=['GET', 'POST', 'PATCH'],
    allow_headers=['*'],
)


def snapshot_origin() -> str:
    return DATA.get('summary', {}).get('data_origin', 'fictitious_csv')


def snapshot_cutoff_label() -> str:
    summary = DATA.get('summary', {})
    if summary.get('as_of_label'):
        return summary['as_of_label']
    legacy = summary.get('as_of')
    if legacy == '31 ago 2026':
        return '31/08/2026'
    return legacy or '31/08/2026'


def db():
    return database_connect(duckdb_path=DB_PATH)


def create_schema(con):
    con.execute('CREATE TABLE IF NOT EXISTS fontes_ingestao (fonte VARCHAR, linhas BIGINT, data_corte VARCHAR, carregado_em TIMESTAMP)')
    con.execute('CREATE TABLE IF NOT EXISTS clientes_canonicos (cliente_id BIGINT PRIMARY KEY, nome VARCHAR, segmento VARCHAR, tipo_contrato VARCHAR, municipio VARCHAR, uf VARCHAR)')
    con.execute('CREATE TABLE IF NOT EXISTS features_cliente (cliente_id BIGINT, data_corte VARCHAR, features_json VARCHAR)')
    con.execute('CREATE TABLE IF NOT EXISTS notas_risco (cliente_id BIGINT, data_corte VARCHAR, nota INTEGER, faixa VARCHAR, fatores_json VARCHAR)')
    con.execute('''
        CREATE TABLE IF NOT EXISTS acoes (
            action_id VARCHAR PRIMARY KEY, cliente_id BIGINT, cliente_nome VARCHAR,
            equipe VARCHAR, acao VARCHAR, motivo VARCHAR, status VARCHAR, criado_em TIMESTAMP
        )
    ''')
    con.execute('''
        CREATE TABLE IF NOT EXISTS audit_log (
            audit_id VARCHAR PRIMARY KEY, evento VARCHAR, entidade VARCHAR,
            entidade_id VARCHAR, detalhe_json VARCHAR, criado_em TIMESTAMP
        )
    ''')
    con.execute('''
        CREATE TABLE IF NOT EXISTS webhook_inbox (
            event_id VARCHAR PRIMARY KEY, fonte VARCHAR, tipo_evento VARCHAR,
            payload_sha256 VARCHAR, payload_json VARCHAR, status VARCHAR, recebido_em TIMESTAMP
        )
    ''')


def populate_snapshot(con, snapshot: dict, replace: bool = False):
    clients = {int(c['id']): c for c in snapshot['clients']}
    if replace:
        for table in ['fontes_ingestao', 'clientes_canonicos', 'features_cliente', 'notas_risco']:
            con.execute(f'DELETE FROM {table}')
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    summary = snapshot['summary']
    source_rows = [
        ('Bitrix24 · empresas/pontos/chamados/cancelamentos/faturamento', summary['companies_total'] + summary['points_total'] + summary['tickets_total'] + summary['full_cancellations'] + summary['point_cancellations'], summary['as_of'], now),
        ('Omie · contas a receber', summary['invoices_total'], summary['as_of'], now),
        ('Zabbix · eventos', summary['zabbix_events_total'], summary['as_of'], now),
    ]
    con.executemany('INSERT INTO fontes_ingestao VALUES (?, ?, ?, ?)', source_rows)
    for c in clients.values():
        con.execute('INSERT INTO clientes_canonicos VALUES (?, ?, ?, ?, ?, ?)', [c['id'], c['name'], c.get('segment',''), c.get('contract_type',''), c.get('city',''), c.get('state','')])
        con.execute('INSERT INTO features_cliente VALUES (?, ?, ?)', [c['id'], summary['as_of'], json.dumps(c.get('features',{}), ensure_ascii=False)])
        con.execute('INSERT INTO notas_risco VALUES (?, ?, ?, ?, ?)', [c['id'], summary['as_of'], c.get('risk',0), c.get('tier',''), json.dumps({'fatores':c.get('component_scores',{}),'evidencias':c.get('reasons',[])}, ensure_ascii=False)])


def init_db():
    with db() as con:
        create_schema(con)
        loaded = con.execute('SELECT COUNT(*) FROM clientes_canonicos').fetchone()[0]
        if loaded == 0:
            populate_snapshot(con, DATA)
        else:
            con.execute('BEGIN TRANSACTION')
            populate_snapshot(con, DATA, replace=True)
            con.execute('COMMIT')


init_db()


def require_api_key(x_api_key: str = Header(default='')) -> bool:
    expected = os.getenv('API_ACCESS_KEY', '').strip()
    if expected and not hmac.compare_digest(expected, x_api_key.strip()):
        raise HTTPException(status_code=401, detail='Chave de acesso inválida ou ausente.')
    return True


def audit_event(event: str, entity: str, entity_id: str | int, details: dict | None = None) -> None:
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with db() as con:
        con.execute(
            'INSERT INTO audit_log VALUES (?, ?, ?, ?, ?, ?)',
            [str(uuid.uuid4()), event, entity, str(entity_id), json.dumps(details or {}, ensure_ascii=False), now],
        )


def reload_snapshot_if_changed() -> None:
    global DATA, DATA_MTIME, CLIENTS
    try:
        current_mtime = DATA_PATH.stat().st_mtime_ns
        if current_mtime == DATA_MTIME:
            return
        snapshot = json.loads(DATA_PATH.read_text(encoding='utf-8'))
        with db() as con:
            con.execute('BEGIN TRANSACTION')
            populate_snapshot(con, snapshot, replace=True)
            con.execute('COMMIT')
        DATA = snapshot
        CLIENTS = {int(c['id']): c for c in snapshot['clients']}
        DATA_MTIME = current_mtime
        audit_event('snapshot_recarregado', 'snapshot', snapshot['summary'].get('as_of',''), {'clientes': len(CLIENTS)})
    except Exception:
        # Keep the last-known-good snapshot available; the error is surfaced in server logs.
        import logging
        logging.exception('Falha ao recarregar snapshot; mantendo a versão anterior.')


@app.middleware('http')
async def snapshot_reload_middleware(request, call_next):
    reload_snapshot_if_changed()
    return await call_next(request)


def get_client(client_id: int):
    client = CLIENTS.get(int(client_id))
    if client is None:
        raise HTTPException(status_code=404, detail='Cliente não encontrado na amostra do protótipo.')
    return client


def playbook_for(client: dict):
    scores = client.get('component_scores', {})
    key_map = {
        'Rede': 'tecnico',
        'Suporte': 'atendimento',
        'Financeiro': 'financeiro',
        'Histórico de cancelamento de ponto': 'historico_pontos',
    }
    dominant = max(scores, key=scores.get) if scores else 'Rede'
    key = key_map.get(dominant, 'tecnico')
    return key, PLAYBOOKS[key]


class ActionCreate(BaseModel):
    cliente_id: int
    equipe: Optional[str] = None
    acao: Optional[str] = None
    motivo: Optional[str] = None
    responsavel: Optional[str] = Field(default=None, description='Campo futuro; sem atribuição real neste protótipo')


class ActionUpdate(BaseModel):
    status: str = Field(pattern='^(Atribuída|Em andamento|Concluída|Ignorada)$')


@app.get('/health')
def health():
    return {'status': 'ok', 'ambiente': 'demonstracao', 'dados_ficticios': snapshot_origin() == 'fictitious_csv', 'origem_snapshot': snapshot_origin(), 'data_corte': snapshot_cutoff_label(), 'api_key_protegida': bool(os.getenv('API_ACCESS_KEY')), 'modelo_challenger_carregado': model_available(), 'llm_configurada': llm_configured()}


@app.get('/resumo')
def resumo():
    return DATA['summary']


@app.get('/conectores')
def conectores():
    configured_webhooks = [s for s in ['bitrix24','omie','zabbix'] if os.getenv(f'WEBHOOK_SECRET_{s.upper()}')]
    origin = snapshot_origin()
    return {
        'snapshot': {'origem': origin, 'data_corte': snapshot_cutoff_label(), 'notice': DATA.get('notice', '')},
        'csv': {'configurado': True, 'ativo': origin in {'fictitious_csv','external_csv'}, 'modo': 'snapshot atual gerado via CSV' if origin in {'fictitious_csv','external_csv'} else 'adaptador disponível; snapshot atual não veio de CSV'},
        'rest': connector_status(),
        'webhooks': {
            'configurado': bool(configured_webhooks), 'ativo': bool(configured_webhooks),
            'fontes_configuradas': configured_webhooks,
            'nota': 'Receiver HMAC aceita metadados no inbox; a normalização para features ainda exige mapeamento do tenant.',
        },
    }


@app.get('/benchmark')
def benchmark():
    metadata = get_model_metadata()
    return {
        'modelo': metadata.get('model_name'),
        'status': metadata.get('status', 'indisponivel'),
        'data_origem_treino': metadata.get('data_origin'),
        'alvo': metadata.get('target'),
        'cutoff_data': metadata.get('cutoff_data'),
        'cortes_treino': metadata.get('training_snapshots', []),
        'cortes_teste': metadata.get('test_snapshots', []),
        'amostras': {k: metadata.get(k) for k in ['train_rows','train_positives','test_rows','test_positives']},
        'avaliacao': metadata.get('evaluation', {}),
        'calibracao': metadata.get('calibration'),
        'limitacoes': metadata.get('limitations', []),
        'top_features_shap': metadata.get('top_shap_features_sample_log_odds', [])[:10],
    }


@app.get('/persistencia', dependencies=[Depends(require_api_key)])
def persistencia():
    tables = ['fontes_ingestao','clientes_canonicos','features_cliente','notas_risco','acoes','audit_log','webhook_inbox']
    with db() as con:
        return {table: con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0] for table in tables}


@app.get('/auditoria', dependencies=[Depends(require_api_key)])
def listar_auditoria(limit: int = Query(default=50, ge=1, le=500)):
    with db() as con:
        rows = con.execute(
            'SELECT audit_id, evento, entidade, entidade_id, detalhe_json, criado_em FROM audit_log ORDER BY criado_em DESC LIMIT ?',
            [limit],
        ).fetchall()
    keys = ['audit_id','evento','entidade','entidade_id','detalhe_json','criado_em']
    return [dict(zip(keys, row)) for row in rows]


@app.post('/webhooks/{source}', status_code=202)
async def receive_webhook(source: str, request: Request):
    source = source.lower()
    if source not in {'bitrix24','omie','zabbix'}:
        raise HTTPException(status_code=404, detail='Fonte de webhook não suportada.')
    secret = os.getenv(f'WEBHOOK_SECRET_{source.upper()}')
    if not secret:
        raise HTTPException(status_code=503, detail='Webhook não configurado para esta fonte.')
    raw = await request.body()
    if len(raw) > 1_000_000:
        raise HTTPException(status_code=413, detail='Payload acima do limite de 1 MB.')
    signature = request.headers.get('X-CX-Signature', '').removeprefix('sha256=').strip()
    expected = hmac.new(secret.encode('utf-8'), raw, hashlib.sha256).hexdigest()
    if not signature or not hmac.compare_digest(signature, expected):
        raise HTTPException(status_code=401, detail='Assinatura HMAC inválida.')
    try:
        payload = json.loads(raw.decode('utf-8'))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise HTTPException(status_code=400, detail='Payload deve ser JSON UTF-8 válido.')
    if not isinstance(payload, dict):
        raise HTTPException(status_code=400, detail='Payload deve ser um objeto JSON.')
    event_type = str(payload.get('event') or payload.get('type') or payload.get('action') or 'evento')[:200]
    digest = hashlib.sha256(raw).hexdigest()
    event_id = str(uuid.uuid4())
    raw_payload = json.dumps(payload, ensure_ascii=False) if os.getenv('WEBHOOK_STORE_RAW', '').lower() == 'true' else None
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with db() as con:
        con.execute(
            'INSERT INTO webhook_inbox VALUES (?, ?, ?, ?, ?, ?, ?)',
            [event_id, source, event_type, digest, raw_payload, 'recebido_pendente_normalizacao', now],
        )
    audit_event('webhook_recebido', source, event_id, {'tipo': event_type, 'sha256': digest, 'payload_armazenado': raw_payload is not None})
    return {
        'event_id': event_id, 'fonte': source, 'tipo': event_type, 'sha256': digest,
        'payload_armazenado': raw_payload is not None,
        'status': 'recebido_pendente_normalizacao',
        'nota': 'Este receiver valida HMAC e registra inbox; não altera o score nem atualiza features automaticamente.',
    }


@app.get('/webhooks/inbox', dependencies=[Depends(require_api_key)])
def webhook_inbox(limit: int = Query(default=50, ge=1, le=500)):
    with db() as con:
        rows = con.execute(
            'SELECT event_id, fonte, tipo_evento, payload_sha256, status, recebido_em FROM webhook_inbox ORDER BY recebido_em DESC LIMIT ?',
            [limit],
        ).fetchall()
    keys = ['event_id','fonte','tipo_evento','payload_sha256','status','recebido_em']
    return [dict(zip(keys, row)) for row in rows]


@app.get('/clientes', dependencies=[Depends(require_api_key)])
def listar_clientes(
    risco: Optional[str] = Query(default=None, description='alto, atencao ou acompanhar'),
    q: Optional[str] = None,
    motivo: Optional[str] = None,
    limit: int = Query(default=1000, ge=1, le=1000),
):
    rows = list(CLIENTS.values())
    risk_map = {'alto': 'Alto', 'atencao': 'Atenção', 'atenção': 'Atenção', 'acompanhar': 'Acompanhar'}
    if risco:
        tier = risk_map.get(risco.lower())
        if tier:
            rows = [c for c in rows if c.get('tier') == tier]
    if q:
        needle = q.strip().lower()
        rows = [c for c in rows if needle in ' '.join([str(c.get('name','')), str(c.get('sector','')), str(c.get('city',''))]).lower()]
    if motivo:
        needle = motivo.strip().lower()
        rows = [c for c in rows if needle in ' '.join(c.get('reasons', [])).lower()]
    rows.sort(key=lambda c: c.get('risk', 0), reverse=True)
    return [
        {
            'id': c['id'], 'nome': c['name'], 'segmento': c['segment'], 'municipio': c['city'],
            'risco': c['risk'], 'faixa': c['tier'], 'motivos': c['reasons'], 'equipe': c['owner'],
            'acao_sugerida': c['action'], 'receita_mensal': c.get('monthly_revenue', 0),
        }
        for c in rows[:limit]
    ]


@app.get('/clientes/{client_id}/risco', dependencies=[Depends(require_api_key)])
def risco_cliente(client_id: int):
    c = get_client(client_id)
    key, playbook = playbook_for(c)
    scores = c.get('component_scores', {})
    top_factors = sorted(scores.items(), key=lambda item: item[1], reverse=True)[:3]
    return {
        'cliente': {'id': c['id'], 'nome': c['name'], 'segmento': c['segment'], 'tipo_contrato': c['contract_type'], 'municipio': c['city']},
        'nota_risco': c['risk'],
        'faixa': c['tier'],
        'modelo': 'scorecard ponderado governa a faixa; modelo logístico é challenger experimental, sem decisão automática',
        'janela_avaliada': f'90 dias até {snapshot_cutoff_label()}',
        'top_fatores': [{'fator': name, 'contribuicao_score': value} for name, value in top_factors],
        'evidencias': c.get('reasons', []),
        'features': c.get('features', {}),
        'playbook': {'categoria': playbook['nome'], 'chave': key, 'equipe': playbook['equipe'], 'acao': playbook['acao'], 'prazo': playbook['prazo']},
        'modelo_challenger': score_model_client(c),
        'observacao': 'O scorecard governa a faixa e o playbook. O modelo logístico e SHAP são um challenger experimental, sem calibração e sem ação automática.',
    }


@app.post('/clientes/{client_id}/resumo', dependencies=[Depends(require_api_key)])
def resumo_assistido(client_id: int):
    client = get_client(client_id)
    facts = risco_cliente(client_id)
    result = summarize_with_llm(client, facts)
    audit_event('resumo_assistido', 'cliente', client_id, {'origem': result.get('origem'), 'status': result.get('status')})
    return result


@app.get('/clientes/{client_id}/linha-do-tempo', dependencies=[Depends(require_api_key)])
def linha_do_tempo(client_id: int):
    c = get_client(client_id)
    return {'cliente_id': client_id, 'cliente': c['name'], 'eventos': c.get('timeline', [])}


@app.post('/acoes', status_code=201, dependencies=[Depends(require_api_key)])
def criar_acao(body: ActionCreate):
    c = get_client(body.cliente_id)
    _, playbook = playbook_for(c)
    action_id = str(uuid.uuid4())
    equipe = body.equipe or playbook['equipe']
    acao = body.acao or playbook['acao']
    motivo = body.motivo or '; '.join(c.get('reasons', [])[:3])
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    with db() as con:
        con.execute(
            'INSERT INTO acoes VALUES (?, ?, ?, ?, ?, ?, ?, ?)',
            [action_id, body.cliente_id, c['name'], equipe, acao, motivo, 'Atribuída', now],
        )
    audit_event('acao_criada', 'acao', action_id, {'cliente_id': body.cliente_id, 'equipe': equipe, 'status': 'Atribuída'})
    return {'action_id': action_id, 'cliente_id': body.cliente_id, 'cliente': c['name'], 'equipe': equipe, 'acao': acao, 'motivo': motivo, 'status': 'Atribuída', 'criado_em': now.isoformat()+'Z', 'integracao_bitrix': 'simulada; nenhuma tarefa real foi criada'}


@app.get('/acoes', dependencies=[Depends(require_api_key)])
def listar_acoes():
    with db() as con:
        rows = con.execute('SELECT action_id, cliente_id, cliente_nome, equipe, acao, motivo, status, criado_em FROM acoes ORDER BY criado_em DESC').fetchall()
    keys = ['action_id','cliente_id','cliente_nome','equipe','acao','motivo','status','criado_em']
    return [dict(zip(keys, row)) for row in rows]


@app.patch('/acoes/{action_id}', dependencies=[Depends(require_api_key)])
def atualizar_acao(action_id: str, body: ActionUpdate):
    with db() as con:
        found = con.execute('SELECT action_id FROM acoes WHERE action_id = ?', [action_id]).fetchone()
        if not found:
            raise HTTPException(status_code=404, detail='Ação não encontrada.')
        con.execute('UPDATE acoes SET status = ? WHERE action_id = ?', [body.status, action_id])
        row = con.execute('SELECT action_id, cliente_id, cliente_nome, equipe, acao, motivo, status, criado_em FROM acoes WHERE action_id = ?', [action_id]).fetchone()
    audit_event('acao_status_alterado', 'acao', action_id, {'status': body.status})
    keys = ['action_id','cliente_id','cliente_nome','equipe','acao','motivo','status','criado_em']
    return dict(zip(keys, row))

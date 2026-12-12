from __future__ import annotations

import hashlib
import hmac
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import pandas as pd
import requests

ROOT = Path(__file__).resolve().parents[1]
_TEMP = tempfile.TemporaryDirectory(prefix='central-cx-tests-')
TEST_DIR = Path(_TEMP.name)
SNAPSHOT = TEST_DIR / 'data.json'
DB = TEST_DIR / 'test.duckdb'
shutil.copyfile(ROOT / 'data.json', SNAPSHOT)
os.environ['DUCKDB_PATH'] = str(DB)
os.environ['SNAPSHOT_PATH'] = str(SNAPSHOT)
for key in [
    'DATABASE_URL','API_ACCESS_KEY','BITRIX24_WEBHOOK_URL','BITRIX24_TABLES_JSON',
    'OMIE_APP_KEY','OMIE_APP_SECRET','OMIE_COLUMN_MAPS_JSON','ZABBIX_API_URL',
    'ZABBIX_API_TOKEN','ZABBIX_COLUMN_MAP_JSON','LLM_BASE_URL','LLM_API_KEY','LLM_MODEL',
]:
    os.environ[key] = ''
os.environ['APP_ENV'] = 'development'
os.environ['WEBHOOK_SECRET_BITRIX24'] = 'test-secret-for-hmac-12345'
os.environ['WEBHOOK_STORE_RAW'] = 'false'

from fastapi.testclient import TestClient
import api
from database import PostgresConnectionAdapter
from llm_summary import summarize
from privacy import pseudonymize_id, training_export
from rest_connectors import Bitrix24Connector, ConnectorNotConfigured, ConnectorRequestError, OmieConnector, ZabbixConnector
from export_sources import export_rest

CLIENT = TestClient(api.app)


class ProjectTests(unittest.TestCase):
    def test_health_and_model_benchmark(self):
        health = CLIENT.get('/health').json()
        self.assertTrue(health['dados_ficticios'])
        self.assertEqual(health['origem_snapshot'], 'fictitious_csv')
        self.assertEqual(health['data_corte'], '31/08/2026')
        self.assertFalse(health['api_key_protegida'])
        self.assertTrue(health['modelo_challenger_carregado'])
        self.assertFalse(health['llm_configurada'])
        benchmark = CLIENT.get('/benchmark').json()
        self.assertEqual(benchmark['status'], 'challenger_experimental_nao_ativado')
        self.assertEqual(benchmark['data_origem_treino'], 'fictitious_csv')
        self.assertEqual(benchmark['cutoff_data'], '2026-08-31')
        self.assertEqual(benchmark['amostras']['test_positives'], 32)
        self.assertGreater(benchmark['avaliacao']['model']['average_precision'], 0)

    def test_production_startup_rejects_short_api_key(self):
        env = os.environ.copy()
        env['APP_ENV'] = 'production'
        env['API_ACCESS_KEY'] = 'too-short'
        result = subprocess.run([sys.executable, '-c', 'import api'], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('APP_ENV de produção requer API_ACCESS_KEY', result.stderr)

    def test_private_api_routes_accept_optional_shared_key(self):
        key = 'test-api-key-' + 'x' * 32
        with patch.dict(os.environ, {'API_ACCESS_KEY': key}, clear=False):
            self.assertEqual(CLIENT.get('/clientes').status_code, 401)
            self.assertEqual(CLIENT.get('/webhooks/inbox').status_code, 401)
            headers = {'X-API-Key': key}
            self.assertEqual(CLIENT.get('/clientes', headers=headers).status_code, 200)
            self.assertEqual(CLIENT.get('/webhooks/inbox', headers=headers).status_code, 200)
            self.assertTrue(CLIENT.get('/health').json()['api_key_protegida'])

    def test_risk_and_shap_are_separate_from_rule_tier(self):
        risk = CLIENT.get('/clientes/7552/risco').json()
        self.assertEqual(risk['faixa'], 'Alto')
        self.assertIsNotNone(risk['modelo_challenger'])
        self.assertIn('top_fatores_shap', risk['modelo_challenger'])
        self.assertIn('não calibrado', risk['modelo_challenger']['status'])

    def test_llm_falls_back_to_local_factual_summary(self):
        result = CLIENT.post('/clientes/7552/resumo', json={}).json()
        self.assertEqual(result['origem'], 'fallback_local')
        self.assertIn('scorecard demonstrativo', result['resumo'])
        self.assertIn('não altera score', result['aviso'])

    def test_hmac_webhook_inbox_does_not_store_raw_payload_by_default(self):
        raw = json.dumps({'event': 'COMPANY_UPDATE', 'id': 321}, separators=(',', ':')).encode()
        signature = hmac.new(os.environ['WEBHOOK_SECRET_BITRIX24'].encode(), raw, hashlib.sha256).hexdigest()
        response = CLIENT.post('/webhooks/bitrix24', content=raw, headers={'Content-Type':'application/json', 'X-CX-Signature':signature})
        self.assertEqual(response.status_code, 202)
        self.assertFalse(response.json()['payload_armazenado'])
        inbox = CLIENT.get('/webhooks/inbox').json()
        self.assertEqual(inbox[0]['tipo_evento'], 'COMPANY_UPDATE')
        self.assertEqual(inbox[0]['status'], 'recebido_pendente_normalizacao')
        bad = CLIENT.post('/webhooks/bitrix24', content=raw, headers={'Content-Type':'application/json', 'X-CX-Signature':'0'*64})
        self.assertEqual(bad.status_code, 401)

    def test_action_lifecycle_is_audited(self):
        created = CLIENT.post('/acoes', json={'cliente_id':7552})
        self.assertEqual(created.status_code, 201)
        action_id = created.json()['action_id']
        updated = CLIENT.patch(f'/acoes/{action_id}', json={'status':'Em andamento'})
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.json()['status'], 'Em andamento')
        audit = CLIENT.get('/auditoria').json()
        self.assertTrue(any(row['evento'] == 'acao_criada' for row in audit))
        self.assertTrue(any(row['evento'] == 'acao_status_alterado' for row in audit))

    def test_snapshot_hot_reload_updates_api_and_database(self):
        original = json.loads(SNAPSHOT.read_text(encoding='utf-8'))
        revised = dict(original)
        revised['summary'] = dict(original['summary'])
        revised['summary']['active_companies'] += 7
        revised['summary']['data_origin'] = 'rest_api'
        revised['summary']['as_of_label'] = '12/12/2026'
        time.sleep(0.02)
        SNAPSHOT.write_text(json.dumps(revised, ensure_ascii=False), encoding='utf-8')
        self.assertEqual(CLIENT.get('/resumo').json()['active_companies'], 927)
        health = CLIENT.get('/health').json()
        self.assertFalse(health['dados_ficticios'])
        self.assertEqual(health['origem_snapshot'], 'rest_api')
        self.assertIn('12/12/2026', CLIENT.get('/clientes/7552/risco').json()['janela_avaliada'])
        counts = CLIENT.get('/persistencia').json()
        self.assertEqual(counts['clientes_canonicos'], 920)
        self.assertGreater(counts['audit_log'], 0)
        SNAPSHOT.write_text(json.dumps(original, ensure_ascii=False), encoding='utf-8')
        time.sleep(0.02)
        self.assertEqual(CLIENT.get('/resumo').json()['active_companies'], 920)

    def test_privacy_and_db_placeholder_helpers(self):
        self.assertEqual(pseudonymize_id('client-1','some-long-test-secret'), pseudonymize_id('client-1','some-long-test-secret'))
        with self.assertRaises(ValueError):
            pseudonymize_id('client-1','short')
        frame = pd.DataFrame({'client_name':['fake'], 'company_id':[1], 'tickets90':[2]})
        exported = training_export(frame)
        self.assertNotIn('client_name', exported.columns)
        self.assertNotIn('company_id', exported.columns)
        self.assertEqual(PostgresConnectionAdapter._sql('SELECT * FROM a WHERE id = ?'), 'SELECT * FROM a WHERE id = %s')

    def test_bitrix_adapter_requires_portal_mapping(self):
        adapter = Bitrix24Connector(base_url='https://example.invalid/rest', tables={})
        with self.assertRaises(ConnectorNotConfigured):
            adapter.read('bitrix_empresas')

    def test_mapping_json_path_and_empty_rest_export_guard(self):
        mapping_file = TEST_DIR / 'mapping.json'
        mapping_file.write_text(json.dumps({'bitrix_empresas': {'method': 'crm.company.list'}}), encoding='utf-8')
        adapter = Bitrix24Connector(base_url='https://portal.invalid/rest/token', tables='@' + str(mapping_file))
        self.assertIn('bitrix_empresas', adapter.tables)

        output = TEST_DIR / 'rest-export-empty'
        with patch('export_sources.Bitrix24Connector') as bitrix_cls:
            bitrix_cls.return_value.read.return_value = pd.DataFrame()
            with self.assertRaisesRegex(ValueError, 'zero linhas'):
                export_rest(output)
        self.assertEqual(list(output.iterdir()), [])

    def test_rest_connectors_parse_mocked_api_responses(self):
        first = Mock(); first.json.return_value = {'result':[{'ID':'1','TITLE':'Company One'},{'ID':'2','TITLE':'Company Two'}], 'next':2}
        second = Mock(); second.json.return_value = {'result':[{'ID':'3'}]}
        bitrix = Bitrix24Connector(
            base_url='https://portal.invalid/rest/1/token',
            tables={'bitrix_empresas':{'method':'crm.company.list','page_size':2,'max_pages':3,'column_map':{'TITLE':'Nome da empresa'}}},
        )
        bitrix.session.post = Mock(side_effect=[first,second])
        bitrix_result = bitrix.read('bitrix_empresas')
        self.assertEqual(len(bitrix_result),3)
        self.assertIn('Nome da empresa', bitrix_result.columns)
        self.assertEqual(bitrix.session.post.call_args_list[0].kwargs['json']['start'],0)
        self.assertEqual(bitrix.session.post.call_args_list[1].kwargs['json']['start'],2)

        omie_response = Mock(); omie_response.json.return_value = {'clientes_cadastro':[{'codigo_cliente_omie':17}], 'total_de_paginas':1}
        omie = OmieConnector(app_key='fake-key',app_secret='fake-secret',column_maps={'omie_clientes':{'codigo_cliente_omie':'id_cliente'}})
        omie.session.post = Mock(return_value=omie_response)
        self.assertEqual(omie.read('omie_clientes').iloc[0]['id_cliente'],17)

        zabbix_response = Mock(); zabbix_response.json.return_value = {'result':[{'eventid':'100','clock':'1000','hosts':[{'name':'host-demo'}],'tags':[{'tag':'CODIGO_INTEGRACAO_PONTO_ACESSO','value':'P-1'}]}]}
        zabbix = ZabbixConnector(api_url='https://zabbix.invalid/api_jsonrpc.php',token='fake-token')
        zabbix.session.post = Mock(return_value=zabbix_response)
        event = zabbix.read().iloc[0]
        self.assertEqual(event['tag_CODIGO_INTEGRACAO_PONTO_ACESSO'],'P-1')
        self.assertEqual(event['host_name'],'host-demo')

        bitrix.session.post = Mock(side_effect=requests.HTTPError('failed at https://portal.invalid/rest/secret-token'))
        with self.assertRaises(ConnectorRequestError) as raised:
            bitrix.read('bitrix_empresas')
        self.assertNotIn('secret-token', str(raised.exception))

    @patch.dict(os.environ, {'LLM_BASE_URL':'https://llm.invalid/v1','LLM_API_KEY':'dummy-secret-not-used','LLM_MODEL':'fake-model'}, clear=False)
    @patch('llm_summary.requests.post')
    def test_llm_provider_receives_only_calculated_facts(self, post):
        response=Mock()
        response.json.return_value={'choices':[{'message':{'content':json.dumps({'resumo':'Revisar os sinais observados e a missão sugerida.','fatos_usados':['E1']})}}]}
        post.return_value=response
        client={'id':7552,'name':'NOME_FICTICIO_NAO_ENVIAR','risk':63,'tier':'Alto','reasons':['3 sinais observados'],'component_scores':{'Rede':50},'action':'Revisar com equipe'}
        risk={'nota_risco':63,'faixa':'Alto','evidencias':['3 sinais observados'],'playbook':{'categoria':'Rede','acao':'Revisar com equipe','equipe':'NOC'}}
        result=summarize(client,risk)
        self.assertEqual(result['origem'],'llm_openai_compatible')
        sent=json.dumps(post.call_args.kwargs['json'],ensure_ascii=False)
        self.assertNotIn('NOME_FICTICIO_NAO_ENVIAR',sent)
        self.assertNotIn('7552',sent)


if __name__ == '__main__':
    unittest.main()

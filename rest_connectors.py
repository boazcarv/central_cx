"""Credential-gated REST connectors. They are disabled until env/config is supplied.

The per-portal custom-field mappings must be set by the system owner; the code
never calls any external API during import or app startup.
"""
from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import requests


class ConnectorNotConfigured(RuntimeError):
    pass


class ConnectorRequestError(RuntimeError):
    pass


def _load_json_config(raw: str | dict | None) -> dict[str, Any]:
    if isinstance(raw, dict):
        return raw
    text = (raw or '{}').strip()
    if text.startswith('@'):
        path = Path(text[1:]).expanduser()
        if not path.is_absolute():
            path = Path(__file__).resolve().parent / path
        text = path.read_text(encoding='utf-8')
    value = json.loads(text)
    if not isinstance(value, dict):
        raise ValueError('Configuração JSON deve ser um objeto.')
    return value


def _post_json(session: requests.Session, url: str, source: str, **kwargs) -> dict[str, Any]:
    try:
        response = session.post(url, **kwargs)
        response.raise_for_status()
        return response.json()
    except requests.RequestException:
        raise ConnectorRequestError(f'Falha HTTP/transporte em {source}; URL e credenciais foram omitidas.') from None
    except ValueError:
        raise ConnectorRequestError(f'Resposta JSON inválida de {source}; detalhes sensíveis foram omitidos.') from None


class Bitrix24Connector:
    """Bitrix24 incoming-webhook adapter with per-source method/field config.

    BITRIX24_WEBHOOK_URL is the webhook root. BITRIX24_TABLES_JSON maps logical
    source names to {"method": "crm.company.list", "params": {...},
    "items_key": "items"}. Custom Smart Process entity IDs and field maps
    vary by portal and must be supplied in that JSON configuration.
    """

    def __init__(self, base_url: str | None = None, tables: dict | None = None, timeout: float = 20):
        self.base_url = (base_url or os.getenv('BITRIX24_WEBHOOK_URL', '')).strip().rstrip('/')
        raw = tables if tables is not None else os.getenv('BITRIX24_TABLES_JSON', '{}')
        self.tables = _load_json_config(raw)
        self.timeout = timeout
        self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.base_url and self.tables)

    def read(self, source: str) -> pd.DataFrame:
        if not self.configured:
            raise ConnectorNotConfigured('Bitrix24 requer webhook URL e mapeamento dos métodos/campos do portal.')
        config = self.tables.get(source)
        if not config or not config.get('method'):
            raise ConnectorNotConfigured(f'Bitrix24 não tem método configurado para {source}.')
        method = str(config['method']).strip('/')
        if '..' in method:
            raise ValueError('Método Bitrix inválido.')
        url = f'{self.base_url}/{method}.json'
        params = dict(config.get('params', {}))
        items_key = config.get('items_key')
        max_pages = int(config.get('max_pages', 100))
        rows: list[dict[str, Any]] = []
        start = 0
        for _ in range(max_pages):
            body = dict(params)
            body['start'] = start
            data = _post_json(self.session, url, 'Bitrix24', json=body, timeout=self.timeout)
            if data.get('error'):
                raise ConnectorRequestError(f"Bitrix24 retornou erro de API ({str(data.get('error'))[:60]}).")
            result = data.get('result', [])
            if isinstance(result, dict):
                batch = result.get(items_key or 'items', [])
            else:
                batch = result
            if not isinstance(batch, list):
                raise ConnectorRequestError(f'Resposta Bitrix não contém uma lista para {source}.')
            rows.extend(x for x in batch if isinstance(x, dict))
            next_start = data.get('next')
            if next_start is None or not batch:
                break
            start = int(next_start)
        frame = pd.DataFrame(rows)
        column_map = config.get('column_map', {})
        return frame.rename(columns=column_map) if column_map else frame


class OmieConnector:
    """Omie API adapter for client and receivables listing calls."""

    ENDPOINTS = {
        'omie_clientes': ('geral/clientes/', 'ListarClientes', 'clientes_cadastro'),
        'omie_contas_receber': ('financas/contareceber/', 'ListarContasReceber', 'conta_receber_cadastro'),
    }

    def __init__(self, app_key: str | None = None, app_secret: str | None = None, base_url: str | None = None, timeout: float = 25, column_maps: dict | None = None):
        self.app_key = app_key or os.getenv('OMIE_APP_KEY', '')
        self.app_secret = app_secret or os.getenv('OMIE_APP_SECRET', '')
        self.base_url = (base_url or os.getenv('OMIE_BASE_URL', 'https://app.omie.com.br/api/v1')).rstrip('/')
        self.timeout = timeout
        self.session = requests.Session()
        self.page_size = min(500, int(os.getenv('OMIE_PAGE_SIZE', '100')))
        self.max_pages = int(os.getenv('OMIE_MAX_PAGES', '100'))
        raw_maps = column_maps if column_maps is not None else os.getenv('OMIE_COLUMN_MAPS_JSON', '{}')
        self.column_maps = _load_json_config(raw_maps)

    @property
    def configured(self) -> bool:
        return bool(self.app_key and self.app_secret)

    def read(self, source: str) -> pd.DataFrame:
        if not self.configured:
            raise ConnectorNotConfigured('Omie requer OMIE_APP_KEY e OMIE_APP_SECRET.')
        if source not in self.ENDPOINTS:
            raise KeyError(f'Fonte Omie não suportada: {source}')
        endpoint, method, items_key = self.ENDPOINTS[source]
        url = self.base_url + '/' + endpoint.lstrip('/')
        rows: list[dict[str, Any]] = []
        for page in range(1, self.max_pages + 1):
            body = {
                'call': method,
                'app_key': self.app_key,
                'app_secret': self.app_secret,
                'param': [{'pagina': page, 'registros_por_pagina': self.page_size}],
            }
            data = _post_json(self.session, url, 'Omie', json=body, timeout=self.timeout)
            if data.get('faultstring') or data.get('faultcode'):
                raise ConnectorRequestError('Omie retornou falha na chamada configurada.')
            batch = data.get(items_key, [])
            if not isinstance(batch, list):
                raise ConnectorRequestError(f'Resposta Omie sem lista {items_key}.')
            rows.extend(x for x in batch if isinstance(x, dict))
            total_pages = int(data.get('total_de_paginas', page))
            if page >= total_pages or not batch:
                break
        frame = pd.DataFrame(rows)
        column_map = self.column_maps.get(source, {})
        return frame.rename(columns=column_map) if column_map else frame


class ZabbixConnector:
    """Zabbix JSON-RPC event.get adapter using an API bearer token."""

    def __init__(self, api_url: str | None = None, token: str | None = None, timeout: float = 25, column_map: dict | str | None = None):
        self.api_url = (api_url or os.getenv('ZABBIX_API_URL', '')).strip()
        self.token = token or os.getenv('ZABBIX_API_TOKEN', '')
        self.timeout = timeout
        self.session = requests.Session()
        self.page_size = min(10000, int(os.getenv('ZABBIX_PAGE_SIZE', '1000')))
        self.max_pages = int(os.getenv('ZABBIX_MAX_PAGES', '100'))
        self.column_map = _load_json_config(column_map if column_map is not None else os.getenv('ZABBIX_COLUMN_MAP_JSON', '{}'))

    @property
    def configured(self) -> bool:
        return bool(self.api_url and self.token)

    def read(self, source: str = 'zabbix_eventos') -> pd.DataFrame:
        if source != 'zabbix_eventos':
            raise KeyError(f'Fonte Zabbix não suportada: {source}')
        if not self.configured:
            raise ConnectorNotConfigured('Zabbix requer ZABBIX_API_URL e ZABBIX_API_TOKEN.')
        time_from = os.getenv('ZABBIX_TIME_FROM')
        time_till = os.getenv('ZABBIX_TIME_TILL')
        eventid_from = 0
        rows: list[dict[str, Any]] = []
        for request_id in range(1, self.max_pages + 1):
            params: dict[str, Any] = {
                'output': 'extend', 'selectTags': 'extend', 'selectHosts': 'extend', 'sortfield': 'eventid',
                'sortorder': 'ASC', 'limit': self.page_size, 'eventid_from': eventid_from,
            }
            if time_from:
                params['time_from'] = int(time_from)
            if time_till:
                params['time_till'] = int(time_till)
            data = _post_json(
                self.session, self.api_url, 'Zabbix',
                headers={'Authorization': f'Bearer {self.token}', 'Content-Type': 'application/json-rpc'},
                json={'jsonrpc': '2.0', 'method': 'event.get', 'params': params, 'id': request_id},
                timeout=self.timeout,
            )
            if data.get('error'):
                raise ConnectorRequestError('Zabbix retornou erro na chamada event.get.')
            batch = data.get('result', [])
            if not isinstance(batch, list):
                raise ConnectorRequestError('Resposta Zabbix não contém lista de eventos.')
            if not batch:
                break
            for event in batch:
                row = dict(event)
                tags = row.pop('tags', [])
                hosts = row.pop('hosts', [])
                if hosts and isinstance(hosts[0], dict):
                    row['host_name'] = hosts[0].get('name', '')
                for tag in tags:
                    if isinstance(tag, dict) and tag.get('tag'):
                        row[f'tag_{tag["tag"]}'] = tag.get('value')
                rows.append(row)
            try:
                new_from = int(batch[-1]['eventid']) + 1
            except (KeyError, TypeError, ValueError):
                break
            if len(batch) < self.page_size or new_from <= eventid_from:
                break
            eventid_from = new_from
        frame = pd.DataFrame(rows)
        return frame.rename(columns=self.column_map) if self.column_map else frame


def connector_status() -> dict[str, dict[str, Any]]:
    """Safe readiness summary; never returns URLs, tokens, or API keys."""
    bitrix = Bitrix24Connector()
    omie = OmieConnector()
    zabbix = ZabbixConnector()
    return {
        'bitrix24': {'configurado': bitrix.configured, 'ativo': False, 'nota': 'Ative após revisar métodos e IDs dos processos inteligentes.'},
        'omie': {'configurado': omie.configured, 'ativo': False, 'nota': 'Ative após validar escopo e paginação no tenant.'},
        'zabbix': {'configurado': zabbix.configured, 'ativo': False, 'nota': 'Ative após validar time range e mapeamento de tags.'},
    }

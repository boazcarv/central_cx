"""Optional OpenAI-compatible LLM summarizer; never computes or changes risk."""
from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import json
import os
import re
from typing import Any

import requests


def _config() -> tuple[str, str, str]:
    return (
        os.getenv('LLM_BASE_URL', '').strip().rstrip('/'),
        os.getenv('LLM_API_KEY', '').strip(),
        os.getenv('LLM_MODEL', '').strip(),
    )


def configured() -> bool:
    base_url, api_key, model = _config()
    return bool(base_url and api_key and model)


def _facts(client: dict[str, Any], risk_data: dict[str, Any]) -> dict[str, Any]:
    evidence = risk_data.get('evidencias', client.get('reasons', []))[:4]
    return {
        'faixa_scorecard': risk_data.get('faixa', client.get('tier')),
        'nota_scorecard_0_100': risk_data.get('nota_risco', client.get('risk')),
        'janela': risk_data.get('janela_avaliada', '90 dias até 31/08/2026'),
        'evidencias': [{'id': f'E{i+1}', 'texto': text} for i, text in enumerate(evidence)],
        'componentes_scorecard': client.get('component_scores', {}),
        'categoria_playbook': (risk_data.get('playbook') or {}).get('categoria'),
        'acao_sugerida': (risk_data.get('playbook') or {}).get('acao', client.get('action')),
        'equipe_sugerida': (risk_data.get('playbook') or {}).get('equipe', client.get('owner')),
    }


def _fallback(facts: dict[str, Any], status: str, reason: str | None = None) -> dict[str, Any]:
    evidences = [item['texto'] for item in facts['evidencias'][:2]]
    evidence_text = '; '.join(evidences) if evidences else 'não há evidência destacada no snapshot'
    summary = (
        f"Faixa {facts.get('faixa_scorecard')} no scorecard demonstrativo ({facts.get('nota_scorecard_0_100')}/100). "
        f"Sinais observados: {evidence_text}. Ação sugerida: {facts.get('acao_sugerida') or 'revisão humana'}."
    )
    return {
        'resumo': summary,
        'origem': 'fallback_local',
        'status': status,
        'motivo': reason or 'LLM não configurada; resumo local baseado somente nas evidências calculadas.',
        'fatos_usados': [item['id'] for item in facts['evidencias'][:2]],
        'aviso': 'Resumo não altera score, faixa, playbook ou decisão; requer revisão humana.',
    }


def summarize(client: dict[str, Any], risk_data: dict[str, Any]) -> dict[str, Any]:
    facts = _facts(client, risk_data)
    base_url, api_key, model = _config()
    if not (base_url and api_key and model):
        return _fallback(facts, 'nao_configurada')

    system = (
        'Você redige um resumo operacional curto em português, usando APENAS o JSON factual fornecido. '
        'Não calcule nem reclassifique risco, não invente causas, probabilidades, eficácia ou dados. '
        'Não crie recomendações diferentes da ação sugerida. Responda em JSON com as chaves '
        '"resumo" (máximo 70 palavras) e "fatos_usados" (lista de IDs E1, E2...).'
    )
    payload = {
        'model': model,
        'temperature': 0.1,
        'max_tokens': 220,
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': json.dumps(facts, ensure_ascii=False)},
        ],
    }
    try:
        response = requests.post(
            f'{base_url}/chat/completions',
            headers={'Authorization': f'Bearer {api_key}', 'Content-Type': 'application/json'},
            json=payload,
            timeout=float(os.getenv('LLM_TIMEOUT_SECONDS', '12')),
        )
        response.raise_for_status()
        content = response.json()['choices'][0]['message']['content']
        if isinstance(content, list):
            content = ''.join(part.get('text', '') for part in content if isinstance(part, dict))
        content = str(content).strip()
        # Tolerate a JSON code fence while still validating the structured result.
        content = re.sub(r'^```(?:json)?\s*|\s*```$', '', content, flags=re.IGNORECASE)
        result = json.loads(content)
        summary = str(result.get('resumo', '')).strip()
        used = result.get('fatos_usados', [])
        allowed_ids = {item['id'] for item in facts['evidencias']}
        if not summary or len(summary) > 900 or not isinstance(used, list) or not set(used).issubset(allowed_ids):
            return _fallback(facts, 'fallback_validacao', 'A resposta não passou pela validação de formato/fatos.')
        allowed_numbers = set(re.findall(r'\d+(?:[.,]\d+)?', json.dumps(facts, ensure_ascii=False)))
        output_numbers = set(re.findall(r'\d+(?:[.,]\d+)?', summary))
        if not output_numbers.issubset(allowed_numbers):
            return _fallback(facts, 'fallback_validacao', 'A resposta introduziu números ausentes das evidências.')
        return {
            'resumo': summary,
            'origem': 'llm_openai_compatible',
            'status': 'ok',
            'modelo': model,
            'fatos_usados': used,
            'aviso': 'LLM usada apenas para redação; não altera score, faixa, playbook ou decisão. Revisão humana necessária.',
        }
    except Exception as exc:
        # Do not return provider responses, URLs, or credentials to the browser.
        return _fallback(facts, 'fallback_erro', f'Falha ao chamar o provedor ({type(exc).__name__}); foi usado o resumo local.')

from __future__ import annotations

import settings  # loads optional project .env before environment-dependent configuration

import html
import json
import os
from pathlib import Path
from typing import Any

import pandas as pd
import requests
import streamlit as st

HERE = Path(__file__).resolve().parent
DATA_PATH = Path(os.getenv('SNAPSHOT_PATH', str(HERE / 'data.json')))
DATA = json.loads(DATA_PATH.read_text(encoding='utf-8'))
API_URL = os.getenv('API_URL', 'http://127.0.0.1:8000').rstrip('/')
API_ACCESS_KEY = os.getenv('API_ACCESS_KEY', '').strip()
API_HEADERS = {'X-API-Key': API_ACCESS_KEY} if API_ACCESS_KEY else {}
SUMMARY = DATA.get('summary', {})
DATA_ORIGIN = SUMMARY.get('data_origin', 'fictitious_csv')
IS_FICTITIOUS = DATA_ORIGIN == 'fictitious_csv'
AS_OF_LABEL = SUMMARY.get('as_of_label') or ('31/08/2026' if SUMMARY.get('as_of') == '31 ago 2026' else SUMMARY.get('as_of', '31/08/2026'))
ORIGIN_LABEL = {'fictitious_csv':'CSV fictício','external_csv':'CSV externo','rest_api':'REST API'}.get(DATA_ORIGIN, DATA_ORIGIN)

st.set_page_config(page_title='Central CX · Interjato', page_icon='◉', layout='wide', initial_sidebar_state='expanded')

st.markdown('''
<style>
:root{--navy:#102437;--navy2:#18394d;--teal:#1ba99c;--mint:#e8f7f3;--ink:#1e394c;--muted:#8093a0;--line:#e6edf0;--bg:#f5f8fa;--white:#fff;--amber:#e7a84e;--red:#da7268}
.stApp{background:var(--bg);color:var(--ink)}
.block-container{max-width:1500px;padding-top:1.65rem;padding-bottom:3rem}
section[data-testid="stSidebar"]{background:var(--navy);border-right:1px solid rgba(255,255,255,.08)}
section[data-testid="stSidebar"] *{color:#e8f0f3}
section[data-testid="stSidebar"] div[role="radiogroup"] label{padding:8px 10px;border-radius:9px}
section[data-testid="stSidebar"] div[role="radiogroup"] label:hover{background:#1a394d}
section[data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p{color:#a8bac4}
[data-testid="stMetric"]{background:#fff;border:1px solid var(--line);padding:15px 17px;border-radius:15px;box-shadow:0 3px 12px rgba(20,48,65,.025)}
[data-testid="stMetricLabel"] p{color:#8093a0;font-size:.78rem;font-weight:650}
[data-testid="stMetricValue"]{color:#1e3d52;font-size:1.6rem;font-weight:800;letter-spacing:-.04em}
[data-testid="stMetricDelta"]{font-size:.7rem}
.stButton>button{border-radius:9px;border:1px solid #d8e5e8;background:#f6fbfa;color:#287f77;font-weight:750;transition:.15s}
.stButton>button:hover{border-color:#2fb3a6;background:#eaf8f4;color:#176e66}
div[data-testid="stDataFrame"]{border:1px solid var(--line);border-radius:12px;overflow:hidden;background:#fff}
.stSelectbox div[data-baseweb="select"]>div,.stTextInput div[data-baseweb="input"]{border-radius:9px}
.stTabs [data-baseweb="tab-list"]{gap:7px}
.stTabs [data-baseweb="tab"]{border-radius:8px 8px 0 0;padding:8px 13px}
hr{border-color:var(--line)}
.eyebrow{color:#168d83;font-size:10px;font-weight:850;letter-spacing:.15em;text-transform:uppercase;margin-bottom:5px}
.hero{background:linear-gradient(112deg,#102a40,#19495c 68%,#1c6864);border-radius:18px;padding:22px 25px;color:#f4fbfa;margin:5px 0 18px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;right:6%;top:-90px;width:260px;height:260px;border:1px solid rgba(255,255,255,.12);border-radius:50%;box-shadow:0 0 0 28px rgba(255,255,255,.03),0 0 0 60px rgba(255,255,255,.02)}
.hero h2{font-size:24px;line-height:1.2;margin:0 0 7px;color:#fff;letter-spacing:-.04em;position:relative;z-index:1}
.hero p{font-size:12px;color:#bdd0d6;max-width:690px;margin:0;line-height:1.6;position:relative;z-index:1}
.hero-badge{display:inline-flex;align-items:center;gap:7px;background:rgba(214,240,90,.12);border:1px solid rgba(214,240,90,.18);color:#e2f47a;padding:5px 9px;border-radius:20px;font-size:9px;font-weight:800;margin-bottom:12px;position:relative;z-index:1}
.panel{background:#fff;border:1px solid var(--line);border-radius:15px;padding:17px 18px;box-shadow:0 4px 14px rgba(20,48,65,.025);margin-bottom:13px}
.panel-title{font-size:13px;font-weight:800;color:#2b4b5f;margin:0 0 3px}
.panel-sub{font-size:10px;color:#8a9ba6;margin:0 0 13px}
.risk-pill{display:inline-flex;align-items:center;gap:5px;padding:4px 8px;border-radius:18px;font-size:9px;font-weight:800}
.risk-high{background:#fff0ed;color:#b64f49}.risk-mid{background:#fff5e6;color:#a66d25}.risk-low{background:#e8f7f3;color:#2d8b7f}
.source-tag{display:inline-block;margin:2px 4px 2px 0;padding:5px 8px;border-radius:7px;background:#eff7f8;color:#54717f;font-size:9px;font-weight:700}
.factor-box{border:1px solid #edf1f3;border-radius:10px;padding:10px 11px;margin:6px 0;background:#fbfcfc}
.factor-box strong{color:#35576c;font-size:10px}.factor-box span{color:#80939f;font-size:9px;display:block;margin-top:3px;line-height:1.4}
.action-box{border-left:3px solid #21aa9c;background:#eff9f6;padding:12px 14px;border-radius:0 10px 10px 0;color:#3a6670;font-size:10px;line-height:1.55}
.info-note{background:#fff8ea;border:1px solid #f0e3c8;color:#8a6c3c;padding:11px 13px;border-radius:10px;font-size:9px;line-height:1.55}
.flow{display:flex;align-items:stretch;gap:8px;flex-wrap:wrap;margin:10px 0 16px}
.flow-card{background:#f8fbfc;border:1px solid #e0eaed;border-radius:11px;padding:11px 12px;min-width:132px;flex:1;color:#37576a;font-size:9px;line-height:1.45}
.flow-card b{display:block;color:#28485c;font-size:10px;margin-bottom:4px}
.flow-arrow{align-self:center;color:#31a79b;font-size:17px;font-weight:800}
.kpi-note{color:#8da0a9;font-size:9px;margin-top:-5px}
.section-caption{font-size:9px;color:#97a5ad;margin-top:4px}
</style>
''', unsafe_allow_html=True)


def api_get(path: str, params: dict | None = None):
    try:
        r = requests.get(f'{API_URL}{path}', params=params, headers=API_HEADERS, timeout=2.5)
        r.raise_for_status()
        return r.json(), True
    except Exception:
        return None, False


def api_post(path: str, payload: dict):
    r = requests.post(f'{API_URL}{path}', json=payload, headers=API_HEADERS, timeout=15 if '/resumo' in path else 4)
    r.raise_for_status()
    return r.json()


def api_patch(path: str, payload: dict):
    r = requests.patch(f'{API_URL}{path}', json=payload, headers=API_HEADERS, timeout=4)
    r.raise_for_status()
    return r.json()


def esc(value: Any) -> str:
    return html.escape(str(value if value is not None else ''))


def tier_class(tier: str) -> str:
    return 'risk-high' if tier == 'Alto' else 'risk-mid' if tier == 'Atenção' else 'risk-low'


def client_rows(risk=None, query=None):
    params = {'limit': 1000}
    if risk and risk != 'Todas':
        params['risco'] = {'Alto':'alto','Atenção':'atencao','Acompanhar':'acompanhar'}.get(risk, '')
    if query:
        params['q'] = query
    results, ok = api_get('/clientes', params)
    if ok and results is not None:
        by_id = {int(c['id']): c for c in DATA.get('clients', [])}
        ordered = [by_id[int(r['id'])] for r in results if int(r.get('id', -1)) in by_id]
        return ordered, True
    rows = DATA.get('clients', [])
    if risk and risk != 'Todas':
        rows = [c for c in rows if c.get('tier') == risk]
    if query:
        q = query.lower()
        rows = [c for c in rows if q in f"{c.get('name','')} {c.get('sector','')} {c.get('city','')}".lower()]
    return rows, False


def get_client_details(client_id: int):
    risk_data, ok = api_get(f'/clientes/{client_id}/risco')
    c = next((x for x in DATA['clients'] if int(x['id']) == int(client_id)), None)
    timeline, _ = api_get(f'/clientes/{client_id}/linha-do-tempo')
    if c is None:
        return None, None, ok
    if not ok or not risk_data:
        risk_data = {
            'cliente': {'id':c['id'],'nome':c['name'],'segmento':c['segment'],'tipo_contrato':c['contract_type'],'municipio':c['city']},
            'nota_risco':c['risk'],'faixa':c['tier'],'top_fatores':[], 'evidencias':c.get('reasons',[]),
            'features':c.get('features',{}),'playbook':{'categoria':'Ação sugerida','equipe':c.get('owner'),'acao':c.get('action'),'prazo':'Revisar conforme SLA'},
            'observacao':'Scorecard demonstrativo; API indisponível, usando snapshot local.'
        }
    if timeline:
        c['timeline'] = timeline.get('eventos', [])
    return c, risk_data, ok


# Sidebar: navigation and data-source status.
with st.sidebar:
    st.markdown('''<div style="display:flex;align-items:center;gap:10px;padding:4px 0 18px"><div style="width:36px;height:36px;border-radius:12px;background:linear-gradient(140deg,#26b8a9,#c9ee65);display:grid;place-items:center;color:#102437;font-size:20px;font-weight:900">◉</div><div><div style="font-size:12px;font-weight:850;color:#f4fbfc;letter-spacing:.04em">CENTRAL CX</div><div style="font-size:9px;color:#91a9b6;letter-spacing:.1em;text-transform:uppercase">Experiência preventiva</div></div></div>''', unsafe_allow_html=True)
    st.markdown('<div style="font-size:9px;color:#7893a1;text-transform:uppercase;letter-spacing:.15em;font-weight:800;margin:5px 0 7px">Workspace</div>', unsafe_allow_html=True)
    page = st.radio('Navegação', ['Visão geral','Clientes em risco','Ações sugeridas','Arquitetura e método'], label_visibility='collapsed')
    st.markdown('<div style="height:12px"></div><div style="border-top:1px solid rgba(255,255,255,.1);padding-top:14px;font-size:9px;color:#90a9b5;font-weight:800;text-transform:uppercase;letter-spacing:.12em">Fontes do snapshot</div>', unsafe_allow_html=True)
    st.markdown('<div style="margin-top:8px"><span class="source-tag">Bitrix24</span><span class="source-tag">Omie</span><span class="source-tag">Zabbix</span></div>', unsafe_allow_html=True)
    health, api_online = api_get('/health')
    if api_online:
        st.markdown(f'<div style="margin-top:12px;font-size:9px;color:#8be0c5">● API FastAPI ativa · corte {esc(health.get("data_corte", AS_OF_LABEL))}</div>', unsafe_allow_html=True)
    else:
        st.markdown('<div style="margin-top:12px;font-size:9px;color:#f4c778">● Usando snapshot local · API fora</div>', unsafe_allow_html=True)
    if IS_FICTITIOUS:
        snapshot_note = 'Base totalmente fictícia. Tarefas são locais; nenhuma integração externa está homologada.'
    else:
        snapshot_note = f'Snapshot {ORIGIN_LABEL} · corte {AS_OF_LABEL}. Semântica/qualidade ainda requer validação; scorecard e challenger não estão aprovados para decisões reais. Tarefas continuam locais.'
    st.markdown(f'<div style="margin-top:14px;font-size:9px;color:#7893a1;line-height:1.55">{esc(snapshot_note)}</div>', unsafe_allow_html=True)

summary = SUMMARY

if page == 'Visão geral':
    st.markdown('<div class="eyebrow">INOVAÇÃO APLICADA · IFRN · GRUPO INTERJATO</div>', unsafe_allow_html=True)
    st.title('Central Inteligente de Experiência do Cliente')
    st.caption('Cruza sinais de rede, suporte e financeiro para antecipar cancelamentos, explicar o risco e orientar a próxima ação.')
    hero_badge = '● PROTÓTIPO · BASE FICTÍCIA' if IS_FICTITIOUS else f'● SNAPSHOT {ORIGIN_LABEL.upper()} · VALIDAÇÃO PENDENTE'
    st.markdown(f'''<div class="hero"><div class="hero-badge">{esc(hero_badge)}</div><h2>Veja o risco. Entenda o motivo. Acione a equipe certa.</h2><p>O scorecard ponderado é demonstrativo; o challenger foi avaliado somente em dados sintéticos. Revise evidências antes de qualquer ação.</p></div>''', unsafe_allow_html=True)
    cols=st.columns(4)
    cols[0].metric('Clientes ativos',f"{summary['active_companies']:,}".replace(',','.'))
    cols[1].metric('Cancelamentos completos',f"{summary['full_cancellations']:,}".replace(',','.'))
    cols[2].metric('Cancelamentos de pontos',f"{summary['point_cancellations']:,}".replace(',','.'))
    cols[3].metric('Fontes representadas','3',f'{ORIGIN_LABEL} · corte {AS_OF_LABEL}')
    data_caption = 'Contagens fictícias. Categorias são calculadas por scorecard demonstrativo.' if IS_FICTITIOUS else 'Contagens do snapshot importado; scorecard/modelo não foram validados para este tenant.'
    st.markdown(f'<div class="section-caption">{esc(data_caption)}</div>',unsafe_allow_html=True)
    st.write('')
    left,right=st.columns([1.15,.85],gap='large')
    with left:
        st.markdown(f'<div class="panel"><div class="panel-title">Distribuição do scorecard</div><div class="panel-sub">Clientes ativos no corte {esc(AS_OF_LABEL)} · índice demonstrativo de 0 a 100, não probabilidade calibrada</div>',unsafe_allow_html=True)
        total=max(1,summary['active_companies'])
        dist=[('Alto',summary['high_risk_demo'],'#d96f64'),('Atenção',summary['medium_risk_demo'],'#e9ae5b'),('Acompanhar',summary['low_risk_demo'],'#43b5a7')]
        for label,count,color in dist:
            pct=100*count/total
            st.markdown(f'<div style="display:flex;justify-content:space-between;color:#718694;font-size:10px;margin:10px 0 4px"><span>{label}</span><b style="color:#345368">{count} · {pct:.1f}%</b></div><div style="height:8px;background:#edf2f3;border-radius:9px;overflow:hidden"><div style="height:100%;width:{pct}%;background:{color};border-radius:9px"></div></div>',unsafe_allow_html=True)
        st.markdown('</div>',unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel"><div class="panel-title">Fluxo da solução</div><div class="panel-sub">Da planilha à missão de atendimento</div>',unsafe_allow_html=True)
        for n,title,desc in [
            ('01','Cruzar fontes','Zabbix + Bitrix24 + Omie, por cliente e ponto.'),
            ('02','Calcular sinais','Janelas de 30, 60 e 90 dias; score explicável.'),
            ('03','Orientar a ação','Fator dominante → playbook → equipe responsável.'),
        ]:
            st.markdown(f'<div class="factor-box"><strong>{n} · {title}</strong><span>{desc}</span></div>',unsafe_allow_html=True)
        st.markdown('</div>',unsafe_allow_html=True)
    st.markdown('<div class="panel"><div class="panel-title">Amostra de clientes para revisão</div><div class="panel-sub">Ranking demonstrativo; abra “Clientes em risco” para filtrar e ver o detalhe.</div>',unsafe_allow_html=True)
    rows,_=client_rows()
    df=pd.DataFrame([{'Cliente':c.get('name'),'Segmento':c.get('segment'),'Município':c.get('city'),'Nota':c.get('risk'),'Faixa':c.get('tier'),'Fator principal':(c.get('reasons') or ['—'])[0],'Equipe':c.get('owner')} for c in rows[:8]])
    st.dataframe(df,width='stretch',hide_index=True)
    st.markdown('</div>',unsafe_allow_html=True)

elif page == 'Clientes em risco':
    st.markdown('<div class="eyebrow">RANKING · EVIDÊNCIAS · AÇÃO</div>',unsafe_allow_html=True)
    st.title('Clientes em risco')
    st.caption('A nota é um índice demonstrativo. Os fatores abaixo vêm de sinais observados antes da data de corte.')
    f1,f2,f3=st.columns([.8,1.1,1.4])
    with f1: risk_filter=st.selectbox('Faixa', ['Todas','Alto','Atenção','Acompanhar'])
    with f2: query=st.text_input('Buscar cliente, setor ou município',placeholder='Ex.: educação, Natal…')
    with f3: factor_filter=st.selectbox('Filtrar por motivo', ['Todos','Rede','Suporte','Financeiro','Histórico de cancelamento de ponto'])
    rows,api_ok=client_rows(risk_filter,query)
    if factor_filter!='Todos':
        key={'Rede':'Rede','Suporte':'Suporte','Financeiro':'Financeiro','Histórico de cancelamento de ponto':'Histórico de cancelamento de ponto'}[factor_filter]
        rows=[c for c in rows if c.get('component_scores',{}).get(key,0)>0]
    if not rows:
        st.info('Nenhum cliente corresponde aos filtros.')
    else:
        display=[]
        for c in rows:
            display.append({'Cliente':c.get('name'),'Segmento':c.get('segment'),'Município':c.get('city'),'Nota':c.get('risk'),'Faixa':c.get('tier'),'Sinal mais forte':(c.get('reasons') or ['—'])[0],'Equipe':c.get('owner')})
        st.markdown(f'<div class="section-caption">Resultados: {len(rows)} clientes de {summary["active_companies"]} ativos. API {"FastAPI" if api_ok else "snapshot local"}.</div>',unsafe_allow_html=True)
        st.dataframe(pd.DataFrame(display),width='stretch',hide_index=True,height=310)
        names={f"{c.get('name')} · {c.get('risk')}/100 · ID {c.get('id')}":c.get('id') for c in rows}
        selected_label=st.selectbox('Abrir ficha do cliente',list(names.keys()),key='risk_client_select')
        cid=int(names[selected_label])
        c,details,detail_api_ok=get_client_details(cid)
        st.divider()
        c1,c2=st.columns([.78,1.22],gap='large')
        with c1:
            st.markdown(f'<div class="panel"><div class="eyebrow">FICHA DO CLIENTE</div><h3 style="margin:5px 0 2px;color:#234358">{esc(c["name"])}</h3><div style="color:#8496a1;font-size:10px">{esc(c.get("sector"))} · {esc(c.get("city"))} · {esc(c.get("segment"))} · {esc(c.get("contract_type"))}</div><div style="margin:13px 0 8px"><span class="risk-pill {tier_class(details.get("faixa",c.get("tier")))}">{esc(details.get("faixa",c.get("tier")))}</span></div><div style="font-size:28px;font-weight:850;color:#23465b;letter-spacing:-.05em">{details.get("nota_risco",c.get("risk"))}<span style="font-size:11px;color:#93a3ad;font-weight:600"> / 100</span></div><div class="section-caption">Scorecard ponderado demonstrativo · não é probabilidade</div></div>',unsafe_allow_html=True)
            st.markdown('<div class="panel"><div class="panel-title">Principais fatores</div><div class="panel-sub">Contribuições das regras do scorecard, que continuam governando faixa e playbook.</div>',unsafe_allow_html=True)
            components=c.get('component_scores',{})
            for name,value in sorted(components.items(),key=lambda x:x[1],reverse=True):
                st.progress(min(100,int(value)),text=f'{name}: {value}/100')
            st.markdown('</div>',unsafe_allow_html=True)
            ml=details.get('modelo_challenger')
            with st.expander('Modelo logístico challenger · experimental'):
                if ml:
                    st.metric('Margem do modelo · logit',f"{ml['margem_logit']:+.3f}")
                    st.caption('Valor de ranking, não probabilidade; não define a faixa nem aciona o playbook. SHAP mostra contribuição em log-odds, não causalidade.')
                    st.dataframe(pd.DataFrame([{'Fator':x['label'],'Grupo':x['categoria'],'Contribuição SHAP (log-odds)':x['contribuicao_log_odds'],'Direção':x['direcao']} for x in ml.get('top_fatores_shap',[])[:5]]),width='stretch',hide_index=True)
                else:
                    st.info('Artefato do challenger não disponível.')
        with c2:
            st.markdown(f'<div class="panel"><div class="panel-title">Sinais por janela</div><div class="panel-sub">Características agregadas no snapshot {esc(ORIGIN_LABEL)}; validade dos campos requer revisão.</div>',unsafe_allow_html=True)
            f=details.get('features',c.get('features',{}))
            t30,t60,t90=st.tabs(['30 dias','60 dias','90 dias'])
            def feature_tab(days,tab):
                with tab:
                    a,b,d=st.columns(3)
                    a.metric('Eventos de rede',f.get(f'outages{days}',0))
                    b.metric('Minutos fora',f'{f.get(f"downtime_minutes{days}",0):,.0f}'.replace(',','.'))
                    d.metric('Pontos afetados',f'{f.get(f"affected_points{days}",0)} · {f.get(f"affected_points_pct{days}",0)}%')
                    x,y,z=st.columns(3)
                    x.metric('Chamados',f.get(f'tickets{days}',0))
                    y.metric('Repetidos',f.get(f'repeated{days}',0))
                    z.metric('SLA descumprido',f.get(f'sla_breaches{days}',0))
                    r,s=st.columns(2)
                    r.metric('Tempo médio de resolução',f'{f.get(f"avg_resolution_hours{days}",0):.1f} h')
                    s.metric('Pagamentos atrasados',f.get(f'late_paid{days}',0))
            feature_tab(30,t30);feature_tab(60,t60);feature_tab(90,t90)
            fin1,fin2,fin3=st.columns(3)
            fin1.metric('Títulos vencidos',f.get('overdue_count',0))
            fin2.metric('Valor em aberto',f'R$ {f.get("overdue_amount",0):,.0f}'.replace(',','.'))
            fin3.metric('Dias de atraso',f'{f.get("overdue_days_max",0):.0f}')
            st.markdown('</div>',unsafe_allow_html=True)
        with st.container(border=True):
            st.markdown('**Contexto do contrato** · variáveis para segmentar e interpretar o score')
            ctx1,ctx2,ctx3,ctx4=st.columns(4)
            ctx1.metric('Tempo de cliente',f"{f.get('company_tenure_days',0)/365:.1f} anos")
            ctx2.metric('Pontos ativos',f.get('active_points',0))
            ctx3.metric('Faturamento mensal',f"R$ {c.get('monthly_revenue',0):,.0f}".replace(',','.'))
            ctx4.metric('Tipo de contrato',c.get('contract_type','—'))
        st.markdown('<div class="panel"><div class="panel-title">Motivo e ação sugerida</div><div class="panel-sub">Top fatores → categoria → playbook. Revisão humana antes de agir.</div>',unsafe_allow_html=True)
        factors=details.get('top_fatores',[])
        if factors:
            chips=''.join(f'<span class="source-tag">{esc(item["fator"])} · {item["contribuicao_score"]}</span>' for item in factors[:3])
            st.markdown(chips,unsafe_allow_html=True)
        for r in details.get('evidencias',c.get('reasons',[]))[:4]:
            st.markdown(f'<div class="factor-box"><strong>✓ Evidência</strong><span>{esc(r)}</span></div>',unsafe_allow_html=True)
        pb=details.get('playbook',{})
        st.markdown(f'<div class="action-box"><b>{esc(pb.get("categoria","Ação preventiva"))} · {esc(pb.get("equipe",c.get("owner")))}</b><br>{esc(pb.get("acao",c.get("action")))}<br><span style="color:#78949b">Prazo: {esc(pb.get("prazo","Revisar conforme SLA"))}</span></div>',unsafe_allow_html=True)
        st.write('')
        if st.button('Criar tarefa de demonstração',key=f'create_{cid}',type='primary'):
            try:
                result=api_post('/acoes',{'cliente_id':cid})
                st.success(f"Tarefa de demonstração registrada para {result['cliente']} · {result['equipe']}.")
                st.caption('Registrada no DuckDB local; nenhuma tarefa real foi criada no Bitrix24.')
            except Exception as e:
                st.error(f'Não foi possível registrar na API. {e}')
        summary_key=f'llm_summary_{cid}'
        if st.button('Gerar resumo assistido',key=f'summary_{cid}'):
            try:
                st.session_state[summary_key]=api_post(f'/clientes/{cid}/resumo',{})
            except Exception as e:
                st.session_state[summary_key]={'resumo':f'Não foi possível gerar o resumo: {e}','origem':'erro'}
        llm_result=st.session_state.get(summary_key)
        if llm_result:
            st.info(llm_result.get('resumo',''))
            st.caption(f"Origem: {llm_result.get('origem','—')} · {llm_result.get('aviso','')}")
        else:
            st.caption('LLM opcional: sem provedor configurado, o botão gera um resumo local factual. O score não é alterado.')
        st.markdown('</div>',unsafe_allow_html=True)
        st.markdown(f'<div class="panel"><div class="panel-title">Linha do tempo</div><div class="panel-sub">Eventos recentes localizados no snapshot, até {esc(AS_OF_LABEL)}.</div>',unsafe_allow_html=True)
        timeline=c.get('timeline',[])
        if timeline:
            st.dataframe(pd.DataFrame([{'Data':e.get('date_label'), 'Fonte':e.get('source'), 'Evento':e.get('title'), 'Detalhe':e.get('detail'), 'Severidade':e.get('severity')} for e in timeline]),width='stretch',hide_index=True)
        else:
            st.caption('Sem eventos exibíveis nesta amostra.')
        st.markdown('</div>',unsafe_allow_html=True)

elif page == 'Ações sugeridas':
    st.markdown('<div class="eyebrow">PLAYBOOKS · RESPONSÁVEIS · ACOMPANHAMENTO</div>',unsafe_allow_html=True)
    st.title('Ações sugeridas')
    st.caption('No piloto, a tarefa é registrada localmente. A integração futura poderá criá-la no Bitrix24 após revisão humana.')
    clients,_=client_rows()
    names={f"{c.get('name')} · {c.get('risk')}/100":c.get('id') for c in clients}
    sel=st.selectbox('Cliente',list(names.keys()),key='action_client_select')
    selected_id=int(names[sel])
    c,detail,_=get_client_details(selected_id)
    pb=detail.get('playbook',{})
    col1,col2=st.columns([1,1],gap='large')
    with col1:
        st.markdown('<div class="panel"><div class="panel-title">Prévia da missão</div><div class="panel-sub">O playbook é selecionado pelo fator dominante no score.</div>',unsafe_allow_html=True)
        st.markdown(f'<span class="risk-pill {tier_class(c.get("tier"))}">{esc(c.get("tier"))} · {c.get("risk")}/100</span>',unsafe_allow_html=True)
        st.markdown(f'<div class="factor-box"><strong>Categoria: {esc(pb.get("categoria","—"))}</strong><span>Equipe responsável: {esc(pb.get("equipe","—"))}</span></div><div class="action-box">{esc(pb.get("acao","—"))}<br><span style="color:#78949b">Prazo: {esc(pb.get("prazo","—"))}</span></div>',unsafe_allow_html=True)
        if st.button('Atribuir missão (demo)',type='primary',key=f'assign_{selected_id}'):
            try:
                res=api_post('/acoes',{'cliente_id':selected_id})
                st.success(f"Missão registrada · {res['equipe']} · status {res['status']}.")
                st.caption('Somente no DuckDB local. Nenhum usuário ou sistema externo foi acionado.')
            except Exception as e: st.error(str(e))
        st.markdown('</div>',unsafe_allow_html=True)
    with col2:
        st.markdown('<div class="panel"><div class="panel-title">Fila registrada</div><div class="panel-sub">Ações criadas durante esta demonstração.</div>',unsafe_allow_html=True)
        actions,ok=api_get('/acoes')
        actions=actions or []
        if actions:
            st.dataframe(pd.DataFrame([{'ID':a['action_id'][:8],'Cliente':a['cliente_nome'],'Equipe':a['equipe'],'Ação':a['acao'],'Status':a['status']} for a in actions]),width='stretch',hide_index=True)
            action_ids={f"{a['cliente_nome']} · {a['action_id'][:8]} · {a['status']}":a['action_id'] for a in actions}
            chosen=st.selectbox('Atualizar status',list(action_ids.keys()))
            new_status=st.selectbox('Novo status',['Em andamento','Concluída','Ignorada'])
            if st.button('Salvar status',key='save_status'):
                try:
                    api_patch(f"/acoes/{action_ids[chosen]}",{'status':new_status})
                    st.success('Status atualizado no DuckDB local.')
                    st.rerun()
                except Exception as e: st.error(str(e))
        else:
            st.info('Ainda não há ações. Crie uma tarefa de demonstração para ver o fluxo.')
        st.markdown('</div>',unsafe_allow_html=True)

else:
    st.markdown('<div class="eyebrow">ARQUITETURA · VALIDAÇÃO · EVOLUÇÃO</div>',unsafe_allow_html=True)
    st.title('Arquitetura e método')
    st.caption('Pipeline da demonstração: snapshot atual → features → scorecard experimental → missão revisável. Integrações e uso operacional exigem homologação.')
    source_status = 'CSV fictício → snapshot local' if IS_FICTITIOUS else f'{ORIGIN_LABEL} → snapshot local; homologação pendente'
    st.markdown(f'<div class="panel"><div class="panel-title">Pipeline proposto</div><div class="panel-sub">Adaptadores desacoplam as fontes do modelo canônico.</div><div class="flow"><div class="flow-card"><b>Fontes</b>Zabbix · Bitrix24 · Omie<br>{esc(source_status)}</div><div class="flow-arrow">→</div><div class="flow-card"><b>Adapters</b>CsvConnector e REST<br>Mapeamentos por tenant</div><div class="flow-arrow">→</div><div class="flow-card"><b>Modelo canônico</b>Cliente → pontos → eventos<br>Chaves e datas normalizadas</div><div class="flow-arrow">→</div><div class="flow-card"><b>Features</b>Janelas 30/60/90d<br>Técnico · suporte · financeiro · contexto</div></div><div class="flow"><div class="flow-card"><b>Scoring service</b>Scorecard demonstrativo + logística experimental<br>SHAP e backtest sintético</div><div class="flow-arrow">→</div><div class="flow-card"><b>API FastAPI</b>/clientes/{{id}}/risco<br>/linha-do-tempo · /acoes</div><div class="flow-arrow">→</div><div class="flow-card"><b>Painel</b>Ranking · filtros · ficha<br>Motivo · playbook · histórico</div><div class="flow-arrow">→</div><div class="flow-card"><b>Bitrix24</b>Criação de tarefa<br>Não ativa; integração local simulada</div></div></div>',unsafe_allow_html=True)
    left,right=st.columns([1.05,.95],gap='large')
    with left:
        st.markdown('<div class="panel"><div class="panel-title">Híbrido: explicável desde o início</div><div class="panel-sub">O scorecard segue como saída principal; a regressão logística foi treinada como challenger, sem ativação operacional.</div>',unsafe_allow_html=True)
        st.markdown('<div class="factor-box"><strong>1 · Regras ponderadas</strong><span>Scorecard legível, motivos verificáveis e playbooks para o MVP.</span></div><div class="factor-box"><strong>2 · Modelo leve</strong><span>Regressão logística treinada em cortes históricos; validação temporal exploratória para cancelamento completo em 90 dias. Gradient Boosting segue como alternativa, se houver mais dados.</span></div><div class="factor-box"><strong>3 · Explicação e ação</strong><span>Top fatores do scorecard e SHAP do challenger experimental. Categoria → playbook YAML → equipe; o modelo não substitui a revisão humana.</span></div>',unsafe_allow_html=True)
        st.markdown('</div>',unsafe_allow_html=True)
    with right:
        st.markdown('<div class="panel"><div class="panel-title">Backtest temporal exploratório</div><div class="panel-sub">Holdout cronológico; janela de 90 dias separada e três cortes de teste.</div>',unsafe_allow_html=True)
        st.markdown('<div class="factor-box"><strong>Precision@K</strong><span>Entre os K clientes que a equipe consegue priorizar, quantos pediram cancelamento completo?</span></div><div class="factor-box"><strong>Recall@K + Average Precision</strong><span>Quantos cancelamentos a fila captura, considerando a classe rara.</span></div><div class="info-note"><b>Rótulo e limite:</b> cancelamento completo nos 90 dias seguintes; cancelamento de ponto é apenas feature. Backtest com 79 desfechos em 8 cortes trimestrais, apenas 1 janela temporal de teste e base fictícia pequena.</div>',unsafe_allow_html=True)
        benchmark_data,benchmark_ok=api_get('/benchmark')
        if benchmark_ok and benchmark_data:
            ev=benchmark_data.get('avaliacao',{})
            model_metrics=ev.get('model',{})
            rule_metrics=ev.get('weighted_rules_baseline',{})
            m1,m2,m3=st.columns(3)
            m1.metric('Average precision · modelo',f"{model_metrics.get('average_precision',0):.3f}",f"{model_metrics.get('average_precision',0)-rule_metrics.get('average_precision',0):+.3f} vs regras")
            m2.metric('Precision@10 · modelo',f"{model_metrics.get('precision_at_10_mean_per_cut',0):.1%}",f"{(model_metrics.get('precision_at_10_mean_per_cut',0)-rule_metrics.get('precision_at_10_mean_per_cut',0)):+.1%} vs regras")
            m3.metric('Recall@10 · modelo',f"{model_metrics.get('recall_at_10_mean_per_cut',0):.1%}",f"{(model_metrics.get('recall_at_10_mean_per_cut',0)-rule_metrics.get('recall_at_10_mean_per_cut',0)):+.1%} vs regras")
            st.caption(f"Teste: {benchmark_data.get('amostras',{}).get('test_rows',0):,} linhas, {benchmark_data.get('amostras',{}).get('test_positives',0)} desfechos; {benchmark_data.get('calibracao','')}")
        st.markdown('</div>',unsafe_allow_html=True)
    st.markdown(f'<div class="panel"><div class="panel-title">Persistência, endpoints e governança</div><div class="panel-sub">FastAPI está ativo; snapshot {esc(ORIGIN_LABEL)} até {esc(AS_OF_LABEL)}. Ações e tarefas continuam locais; score/playbooks requerem homologação para uso real.</div>',unsafe_allow_html=True)
    db_stats,db_ok=api_get('/persistencia')
    if db_ok and db_stats:
        st.dataframe(pd.DataFrame([{'Tabela':k,'Linhas':v} for k,v in db_stats.items()]),width='stretch',hide_index=True)
    connector_data,connector_ok=api_get('/conectores')
    if connector_ok and connector_data:
        snapshot_info=connector_data.get('snapshot',{})
        connector_rows=[{'Conector':f"Snapshot · {snapshot_info.get('origem',ORIGIN_LABEL)}",'Configurado':True,'Ativo':True,'Modo':f"Corte {snapshot_info.get('data_corte',AS_OF_LABEL)}"}]
        connector_rows.append({'Conector':'Adaptador CSV','Configurado':connector_data['csv']['configurado'],'Ativo':connector_data['csv']['ativo'],'Modo':connector_data['csv']['modo']})
        for name,info in connector_data['rest'].items():
            connector_rows.append({'Conector':name.upper(),'Configurado':info['configurado'],'Ativo':info['ativo'],'Modo':info['nota']})
        webhook_info=connector_data.get('webhooks',{})
        connector_rows.append({'Conector':'Webhooks HMAC','Configurado':webhook_info.get('configurado',False),'Ativo':webhook_info.get('ativo',False),'Modo':webhook_info.get('nota','')})
        st.dataframe(pd.DataFrame(connector_rows),width='stretch',hide_index=True)
    endpoint_rows=[
        ('GET /clientes?risco=alto','Lista filtrada e ranking'),
        ('GET /clientes/{id}/risco','Scorecard, SHAP challenger, evidências e playbook'),
        ('GET /benchmark','Backtest temporal exploratório'),
        ('POST /clientes/{id}/resumo','LLM opcional; fallback local sem credenciais'),
        ('POST /webhooks/{source}','Inbox HMAC; aguarda normalização por tenant'),
        ('GET /auditoria','Eventos locais de ação e processamento'),
        ('POST /acoes','Registra tarefa simulada no DuckDB/PostgreSQL'),
    ]
    st.dataframe(pd.DataFrame(endpoint_rows,columns=['Endpoint / integração','Uso']),width='stretch',hide_index=True)
    governance_note = 'Base fictícia; scores demonstrativos, sem probabilidade calibrada. ' if IS_FICTITIOUS else 'Dados externos importados, mas scores e mapeamentos ainda não validados neste tenant. '
    governance_note += 'Ações continuam locais; revisão humana antes de contato. Uma LLM é opcional e apenas redige resumo dos fatos calculados.'
    st.markdown(f'<div class="info-note"><b>Controles:</b> {esc(governance_note)}</div>',unsafe_allow_html=True)
    st.markdown('</div>',unsafe_allow_html=True)

st.markdown('<div style="margin-top:24px;color:#9aa8b0;font-size:9px">Central CX · protótipo demonstrativo · score/challenger experimentais · nenhuma decisão automática ou tarefa externa.</div>',unsafe_allow_html=True)

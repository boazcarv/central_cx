"""Generate the roadmap delivery deck (process, benchmark and references)."""
from __future__ import annotations

import json
from pathlib import Path

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parent
DATA = json.loads((ROOT / 'data.json').read_text(encoding='utf-8'))
META = json.loads((ROOT / 'model_metadata.json').read_text(encoding='utf-8'))
SUMMARY = DATA['summary']
if SUMMARY.get('data_origin', 'fictitious_csv') != 'fictitious_csv' or META.get('data_origin', 'fictitious_csv') != 'fictitious_csv':
    raise SystemExit('Este deck é a apresentação do benchmark fictício. Não o gere sobre snapshots externos; mantenha a apresentação sintética separada.')
METRICS = META['evaluation']
MODEL = METRICS['model']
RULES = METRICS['weighted_rules_baseline']

NAVY = '102437'
NAVY2 = '18394D'
TEAL = '1BA99C'
MINT = 'E8F7F3'
INK = '1E394C'
MUTED = '738894'
PALE = 'F4F8FA'
WHITE = 'FFFFFF'
AMBER = 'E7A84E'
RED = 'DA7268'
LINE = 'DCE7EA'
GREEN = '45B877'
FONT = 'Aptos'

prs = Presentation()
prs.slide_width = Inches(13.333)
prs.slide_height = Inches(7.5)


def rgb(hex_color: str) -> RGBColor:
    return RGBColor.from_string(hex_color)


def set_bg(slide, color: str = PALE):
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = rgb(color)


def text(slide, x, y, w, h, value, size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, valign=MSO_ANCHOR.TOP, margin=0.04, font=FONT):
    box = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = Inches(margin)
    tf.margin_right = Inches(margin)
    tf.margin_top = Inches(margin)
    tf.margin_bottom = Inches(margin)
    tf.vertical_anchor = valign
    p = tf.paragraphs[0]
    p.alignment = align
    p.space_after = Pt(0)
    run = p.add_run()
    run.text = str(value)
    run.font.name = font
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = rgb(color)
    return box


def rect(slide, x, y, w, h, fill, radius=True, line=None):
    shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shape = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = rgb(fill)
    shape.line.color.rgb = rgb(line or fill)
    if radius:
        shape.adjustments[0] = 0.12
    return shape


def add_header(slide, title, kicker='CENTRAL INTELIGENTE DE EXPERIÊNCIA DO CLIENTE'):
    text(slide, 0.55, 0.28, 12.2, 0.28, kicker.upper(), 8.5, TEAL, True)
    text(slide, 0.55, 0.58, 12.2, 0.55, title, 25, NAVY, True)
    rect(slide, 0.55, 1.22, 0.55, 0.045, TEAL, radius=False)


def add_footer(slide, number):
    text(slide, 0.55, 7.18, 9.8, 0.18, 'BASE TOTALMENTE FICTÍCIA · CORTE 31/08/2026 · SCORE NÃO CALIBRADO', 7.2, MUTED, True)
    text(slide, 12.15, 7.14, 0.6, 0.25, f'{number:02d}', 9, MUTED, True, PP_ALIGN.RIGHT)


def card(slide, x, y, w, h, title, body, accent=TEAL, fill=WHITE, title_size=13, body_size=10.5):
    rect(slide, x, y, w, h, fill, line=LINE)
    rect(slide, x, y, 0.07, h, accent, radius=False)
    text(slide, x+0.2, y+0.16, w-0.36, 0.35, title, title_size, NAVY, True)
    text(slide, x+0.2, y+0.56, w-0.36, h-0.68, body, body_size, MUTED)


def slide():
    s = prs.slides.add_slide(prs.slide_layouts[6])
    set_bg(s)
    return s

# 1 Cover
s = slide()
set_bg(s, NAVY)
rect(s, 8.4, -0.35, 5.5, 8.1, NAVY2, radius=True)
rect(s, 9.65, 1.15, 2.15, 2.15, TEAL, radius=True)
text(s, 10.0, 1.58, 1.45, 1.2, '◉', 54, NAVY, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE)
text(s, 0.82, 0.65, 7.4, 0.3, 'PROTÓTIPO ANALÍTICO · INOVAÇÃO APLICADA', 10, '9CE5D9', True)
text(s, 0.82, 1.38, 7.5, 1.75, 'Central Inteligente de\nExperiência do Cliente', 33, WHITE, True)
text(s, 0.85, 3.5, 6.5, 0.9, 'Sinais operacionais → risco explicável → próxima ação revisável', 18, 'C7D9E1', False)
rect(s, 0.85, 5.15, 5.4, 0.62, '204B5B', radius=True)
text(s, 1.05, 5.3, 5.0, 0.3, f"{SUMMARY['active_companies']} clientes ativos · base fictícia · corte 31 ago 2026", 10, WHITE, True)
text(s, 0.85, 6.65, 6.8, 0.3, 'IFRN · Grupo Interjato · demonstração técnica', 9, 'A9BEC8')
text(s, 9.0, 4.1, 3.4, 0.7, 'Protótipo\nfuncional', 19, WHITE, True, PP_ALIGN.CENTER)
text(s, 9.0, 5.35, 3.4, 0.85, 'Não é uma probabilidade\ncalibrada nem decisão automática', 10, 'C7D9E1', False, PP_ALIGN.CENTER)

# 2 Objective
s=slide(); add_header(s,'Da fragmentação de sinais à priorização de atendimento')
text(s,0.62,1.52,12,0.5,'A pergunta do produto',13,TEAL,True)
text(s,0.62,1.92,11.6,0.7,'Quais clientes precisam de revisão humana agora — e que evidências explicam essa prioridade?',22,NAVY,True)
card(s,0.62,3.0,3.85,2.1,'01 · Detectar','Cruzar rede, suporte, financeiro e contexto sem olhar apenas para um evento isolado.',TEAL)
card(s,4.75,3.0,3.85,2.1,'02 · Explicar','Exibir sinais observados, categoria dominante e playbook da equipe responsável.',AMBER)
card(s,8.88,3.0,3.85,2.1,'03 · Revisar e agir','Registrar uma missão local; uma pessoa valida a evidência antes de qualquer contato.',GREEN)
rect(s,0.62,5.55,12.1,0.72,MINT,line=MINT)
text(s,0.88,5.76,11.6,0.28,'Princípio de segurança: o score apoia a fila, não substitui o julgamento da equipe.',12,NAVY,True)
add_footer(s,2)

# 3 Synthetic data coverage
s=slide(); add_header(s,'Base fictícia do desafio: escala e cobertura')
text(s,0.62,1.48,12.0,0.3,'Fontes de origem no pacote: Bitrix24 (CRM/faturamento), Omie (contas a receber) e Zabbix (eventos).',10,MUTED)
kpis=[
    ('1.000','empresas'),('920','ativas'),('80','cancelamentos completos'),('58','cancelamentos de pontos'),
    ('4.579','pontos'),('15.831','chamados'),('192.701','eventos Zabbix'),('21.484','títulos financeiros')]
for i,(value,label) in enumerate(kpis):
    col=i%4; row=i//4; x=0.62+col*3.05; y=2.05+row*1.42
    rect(s,x,y,2.82,1.13,WHITE,line=LINE)
    text(s,x+0.18,y+0.14,2.45,0.45,value,23,NAVY,True)
    text(s,x+0.18,y+0.66,2.45,0.25,label,10,MUTED,True)
rect(s,0.62,5.18,12.05,0.9,'FFF6E7',line='F1E3C8')
text(s,0.86,5.38,11.55,0.46,f"43 empresas ainda ativas têm histórico de pedido de cancelamento parcial de ponto. Janela analítica até 31/08/2026; eventos posteriores não entram nas features.",10,'866A3B')
add_footer(s,3)

# 4 Architecture
s=slide(); add_header(s,'Pipeline: adaptadores → modelo canônico → ação')
steps=[
    ('CSV fictício','XLSX do desafio convertido para CSV'),
    ('CsvConnector','Leitura das 8 tabelas de origem'),
    ('Canônico','Cliente → pontos → eventos'),
    ('Features','30 / 60 / 90 dias'),
    ('Score + SHAP','Regras principais; logística challenger'),
    ('API + painel','FastAPI · Streamlit · timeline'),
    ('Persistência','DuckDB; perfil PostgreSQL'),
]
for i,(head,body) in enumerate(steps):
    x=0.48+i*1.83
    rect(s,x,2.0,1.56,1.48,WHITE,line=LINE)
    text(s,x+0.1,2.18,1.36,0.38,head,11,NAVY,True,PP_ALIGN.CENTER)
    text(s,x+0.11,2.72,1.34,0.58,body,8.4,MUTED,False,PP_ALIGN.CENTER)
    if i<len(steps)-1:
        text(s,x+1.59,2.5,0.24,0.25,'→',18,TEAL,True,PP_ALIGN.CENTER)
card(s,0.62,4.15,5.9,1.55,'Hoje, funcional','CSV → snapshot canônico; scoring demonstrativo; API, painel, DuckDB, log de ações e backtest experimental.',TEAL)
card(s,6.8,4.15,5.9,1.55,'Configuração / produção','REST drivers e webhook HMAC existem, mas não estão conectados a tenants. Job diário é configurável; credenciais e mapeamento ainda necessários.',AMBER)
text(s,0.72,6.15,11.9,0.42,'POST /webhooks/{source} valida HMAC e registra metadados; ainda não transforma payload de tenant em features.',9,MUTED)
add_footer(s,4)

# 5 Features
s=slide(); add_header(s,'Sinais por cliente e janelas temporais')
cols=[
    ('REDE','Minutos indisponíveis\nEventos severos / críticos\nPontos afetados e tendência',TEAL),
    ('SUPORTE','Chamados e repetição\nTempo de resolução\nDescumprimentos de SLA',AMBER),
    ('FINANCEIRO','Títulos e valor vencido\nDias em atraso\nPagamentos recebidos tardiamente',RED),
    ('CONTEXTO','Tenure do cliente\nPontos ativos\nContrato público / B2G',GREEN),
]
for i,(title,body,accent) in enumerate(cols):
    x=0.62+i*3.08
    rect(s,x,1.75,2.85,2.13,WHITE,line=LINE)
    rect(s,x,1.75,2.85,0.15,accent,radius=False)
    text(s,x+0.18,2.05,2.5,0.32,title,12,NAVY,True)
    text(s,x+0.18,2.52,2.48,1.0,body,11,MUTED)
text(s,0.62,4.35,12,0.35,'As mesmas famílias são calculadas em janelas móveis:',12,TEAL,True)
for i,days in enumerate(['30 dias','60 dias','90 dias']):
    x=0.62+i*4.1
    rect(s,x,4.9,3.8,0.82,[MINT,'FFF6E7','EEF2FA'][i],line=[MINT,'F2E6D2','E4E9F0'][i])
    text(s,x+0.1,5.13,3.6,0.35,days,16,NAVY,True,PP_ALIGN.CENTER)
text(s,0.72,6.16,11.8,0.35,'Corte estrito: somente eventos anteriores ao snapshot; cancelamento parcial entra como feature, não como churn completo.',9,MUTED)
add_footer(s,5)

# 6 Model
s=slide(); add_header(s,'Método híbrido: scorecard ativo, modelo challenger')
card(s,0.62,1.65,5.75,2.05,'Scorecard principal · ativo','Índice 0–100 por regras ponderadas e categorias técnicas, suporte, financeiro e histórico.\n\nFaixas: Alto ≥60 · Atenção ≥35 · Acompanhar <35.',TEAL)
card(s,6.75,1.65,5.75,2.05,'Regressão logística · challenger','Treinada em snapshots trimestrais com alvo “pedido de cancelamento completo nos próximos 90 dias”.\n\nNão substitui a faixa do scorecard; não está calibrada.',AMBER)
card(s,0.62,4.05,5.75,1.62,'SHAP local','Mostra contribuições do challenger em log-odds. É explicação do modelo, não causalidade; o scorecard continua governando a ação.',NAVY2)
card(s,6.75,4.05,5.75,1.62,'Playbook YAML','Motivo dominante → equipe → ação e prazo sugeridos. A pessoa revisa evidências antes de abrir qualquer tarefa.',GREEN)
text(s,0.68,6.15,11.8,0.3,'Nenhum score é apresentado como probabilidade calibrada; nenhuma eficácia de retenção foi inferida.',9,RED,True)
add_footer(s,6)

# 7 Benchmark
s=slide(); add_header(s,'Backtest temporal exploratório: modelo vs regras')
text(s,0.62,1.47,12.0,0.35,'Holdout cronológico; treina até 2025-09, testa em 2025-12 / 2026-03 / 2026-06. Sem embaralhar linhas.',10,MUTED)
metrics=[
    ('Average Precision',MODEL['average_precision'],RULES['average_precision']),
    ('Precision@10 · média dos cortes',MODEL['precision_at_10_mean_per_cut'],RULES['precision_at_10_mean_per_cut']),
    ('Recall@10 · média dos cortes',MODEL['recall_at_10_mean_per_cut'],RULES['recall_at_10_mean_per_cut']),
]
for i,(label,ml,rule) in enumerate(metrics):
    y=2.0+i*1.25
    text(s,0.7,y,3.1,0.3,label,11,NAVY,True)
    # bars use a fixed visual scale; labels carry exact numbers
    maxv=max(ml,rule)*1.25
    base_x=4.0
    w1=5.5*(ml/maxv); w2=5.5*(rule/maxv)
    rect(s,base_x,y,5.5,0.28,'E7EEF1',radius=True)
    rect(s,base_x,y,w1,0.28,TEAL,radius=True)
    text(s,9.65,y-0.02,0.75,0.3,f'{ml:.3f}' if i==0 else f'{ml:.1%}',10,NAVY,True)
    rect(s,base_x,y+0.38,5.5,0.28,'E7EEF1',radius=True)
    rect(s,base_x,y+0.38,w2,0.28,AMBER,radius=True)
    text(s,9.65,y+0.36,0.75,0.3,f'{rule:.3f}' if i==0 else f'{rule:.1%}',10,NAVY,True)
    text(s,10.55,y-0.02,1.8,0.3,'Logística',8,TEAL,True)
    text(s,10.55,y+0.36,1.8,0.3,'Scorecard',8,AMBER,True)
rect(s,0.62,5.95,12.0,0.56,'FFF6E7',line='F1E3C8')
text(s,0.84,6.10,11.5,0.24,f"Teste: {META['test_rows']:,} snapshots de cliente · {META['test_positives']} desfechos; treino: {META['train_rows']:,} linhas · {META['train_positives']} positivos. Uma única janela temporal de teste; resultado exploratório.",8.7,'866A3B')
add_footer(s,7)

# 8 Prototype surface
s=slide(); add_header(s,'O que a equipe consegue fazer no protótipo')
flow=[
 ('1','Filtrar a fila','Faixa, município, setor e motivo principal.'),
 ('2','Abrir a ficha','Sinais 30/60/90d, contexto contratual e timeline.'),
 ('3','Conferir motivos','Scorecard, fatores SHAP challenger e evidências.'),
 ('4','Revisar missão','Playbook aponta equipe e ação; pessoa confirma.'),
 ('5','Registrar localmente','DuckDB/PostgreSQL opcional; trilha de auditoria.'),
]
for i,(n,title,body) in enumerate(flow):
    y=1.62+i*0.86
    rect(s,0.72,y,0.5,0.5,TEAL if i<3 else NAVY2,radius=True)
    text(s,0.72,y+0.08,0.5,0.22,n,12,WHITE,True,PP_ALIGN.CENTER)
    text(s,1.45,y+0.02,2.6,0.25,title,12,NAVY,True)
    text(s,4.0,y+0.02,8.1,0.46,body,10,MUTED)
rect(s,0.72,6.08,11.95,0.56,MINT,line=MINT)
text(s,0.94,6.22,11.5,0.24,'Resumo assistido: usa provedor OpenAI-compatible se configurado; sem credenciais, mostra fallback factual local. Nunca altera risco.',9.2,NAVY,True)
add_footer(s,8)

# 9 Privacy and guardrails
s=slide(); add_header(s,'Governança e limites explícitos')
card(s,0.62,1.65,3.85,2.0,'Dados','A base fornecida é fictícia. Exportação de treino remove colunas de identificação direta; entradas reais exigem base legal, retenção e revisão de privacidade.',TEAL)
card(s,4.75,1.65,3.85,2.0,'Auditoria','Ações, alterações de status, webhooks recebidos e resumo assistido registram evento/status. O inbox guarda hash/metadados; payload bruto é desativado por padrão.',AMBER)
card(s,8.88,1.65,3.85,2.0,'Revisão humana','Scorecard não executa decisão. Modelo challenger, SHAP e resumo LLM são assistivos e não substituem análise do time.',RED)
card(s,0.62,4.15,5.9,1.45,'Sem alegação causal','O benchmark avalia ranking em snapshots sintéticos; não mede se uma ação reduz cancelamentos.',NAVY2)
card(s,6.8,4.15,5.9,1.45,'Credenciais não incluídas','Tokens ficam em variáveis de ambiente; URLs/segredos não são exibidos nos endpoints de status nem incluídos no deck.',GREEN)
text(s,0.68,6.12,12.0,0.32,'O perfil PostgreSQL do Compose usa credenciais locais de demonstração: altere-as antes de qualquer exposição.',9,RED,True)
add_footer(s,9)

# 10 Completion matrix
s=slide(); add_header(s,'Status de entrega: ativo, configurável e ainda pendente')
items=[
 ('Ativo e verificado','CSV → snapshot · features · scorecard · SHAP challenger · FastAPI · Streamlit · ações locais · DuckDB · testes'),
 ('Implementado, requer configuração','Job diário · Postgres profile · REST clients · webhook HMAC · LLM OpenAI-compatible · pseudonimização HMAC'),
 ('Não validado neste ambiente','Conexão real Bitrix24/Omie/Zabbix · provider LLM · PostgreSQL service · Docker Compose end-to-end'),
 ('Não é resultado comprovado','Calibração · generalização para dados reais · impacto causal em retenção · critérios de produção'),
]
for i,(head,body) in enumerate(items):
    y=1.62+i*1.03
    accent=[TEAL,AMBER,RED,NAVY2][i]
    rect(s,0.72,y,11.95,0.78,WHITE,line=LINE)
    rect(s,0.72,y,0.08,0.78,accent,radius=False)
    text(s,0.96,y+0.11,2.8,0.25,head,11,NAVY,True)
    text(s,3.75,y+0.1,8.55,0.5,body,9.1,MUTED)
text(s,0.75,6.02,11.8,0.42,'Para ativar integrações reais ainda faltam credenciais, permissões, mapeamento dos campos customizados e aprovação de segurança.',9,RED,True)
add_footer(s,10)

# 11 References
s=slide(); add_header(s,'Referências e bases metodológicas')
refs=[
 ('Lundberg & Lee (2017) · SHAP','A Unified Approach to Interpreting Model Predictions','https://arxiv.org/abs/1705.07874'),
 ('scikit-learn · TimeSeriesSplit','Validação cronológica evita treinar no futuro e testar no passado.','https://scikit-learn.org/stable/modules/generated/sklearn.model_selection.TimeSeriesSplit.html'),
 ('scikit-learn · average_precision_score','Definição de Average Precision usada no backtest.','https://scikit-learn.org/stable/modules/generated/sklearn.metrics.average_precision_score.html'),
 ('Planalto · Lei nº 13.709/2018','Lei Geral de Proteção de Dados Pessoais (LGPD).','https://www.planalto.gov.br/ccivil_03/_ato2015-2018/2018/lei/l13709.htm'),
 ('Bitrix24 REST · Webhooks','Webhooks de entrada/saída, escopos e uso de segredos.','https://apidocs.bitrix24.com/local-integrations/local-webhooks.html'),
 ('Omie · Portal do Desenvolvedor','Catálogo oficial de APIs e autenticação de aplicações.','https://developer.omie.com.br/'),
 ('Zabbix API · event.get','Referência oficial para busca de eventos.','https://www.zabbix.com/documentation/current/en/manual/api/reference/event/get'),
]
for i,(title,desc,url) in enumerate(refs):
    y=1.55+i*0.69
    text(s,0.7,y,3.1,0.28,title,9.4,NAVY,True)
    text(s,3.55,y,5.55,0.38,desc,8.5,MUTED)
    box=text(s,9.25,y,3.4,0.35,url,7.2,TEAL,False)
    p=box.text_frame.paragraphs[0]
    if p.runs:
        p.runs[0].hyperlink.address=url
text(s,0.72,6.58,11.9,0.24,'Métricas e valores do backtest deste deck foram calculados localmente sobre snapshots fictícios do desafio.',8,MUTED,False)
add_footer(s,11)

out = ROOT / 'apresentacao_roadmap.pptx'
prs.save(out)
print(f'Wrote {out} ({out.stat().st_size:,} bytes, {len(prs.slides)} slides)')

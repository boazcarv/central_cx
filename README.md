# Central Inteligente de Experiência do Cliente

Protótipo alinhado ao roadmap: **sinais → score explicável → evidências → playbook → missão revisável**. O pacote e o snapshot usados aqui são fictícios, com corte em **31/08/2026**.

## Entregáveis

- `app.py`: painel Streamlit com ranking/filtros, ficha, sinais de 30/60/90 dias, timeline, playbooks, fila de ações, resumo assistido e benchmark.
- `api.py`: FastAPI com clientes, risco, timeline, ações, benchmark, status de conectores, auditoria, resumo opcional e inbox HMAC.
- `data.json`: snapshot canônico com 920 clientes ativos.
- `connectors.py`, `convert_xlsx_to_csv.py`, `build_snapshot.py`: entrada CSV fictícia, conversão do pacote XLSX e geração de features/snapshot.
- `train_model.py`, `models/logistic_challenger.joblib`, `model_metadata.json`: regressão logística exploratória + explicações SHAP e backtest temporal.
- `ingest_job.py`: execução avulsa ou job diário configurável; o serviço recarrega o snapshot alterado no próximo request.
- `database.py`: DuckDB local por padrão; backend PostgreSQL opcional via `DATABASE_URL`.
- `rest_connectors.py`, `export_sources.py`, `rest_mappings/` e `REST_MAPPING.md`: adaptadores REST, exportação por contrato e guia de mapeamento tenant-específico; integração não homologada.
- `llm_summary.py`: sumarizador OpenAI-compatible opcional; sem credenciais, usa fallback factual local.
- `apresentacao_roadmap.pptx`: processo, arquitetura, benchmark exploratório, governança e referências.

## O que está ativo no protótipo

- Adaptador CSV para os 8 arquivos fictícios, modelo canônico por cliente/pontos/eventos e features técnicas, de suporte, financeiras e de contexto.
- Scorecard ponderado 0–100 (Alto ≥60; Atenção ≥35; Acompanhar <35) como saída que define faixa e playbook.
- API e painel Streamlit; persistência local em DuckDB; criação/status de tarefas **somente locais**.
- Auditoria de ações e de resumos. Treino exportado sem identificadores diretos.
- Modelo logístico challenger com SHAP para comparação; **não substitui o scorecard, não controla ações e não está calibrado**.
- Webhook receiver opcional com HMAC-SHA256. Por padrão armazena metadados e hash, não o payload bruto; não normaliza eventos para features automaticamente.

## Benchmark temporal — resultado exploratório

Usando 8 cortes trimestrais com rótulo “pedido de cancelamento completo nos próximos 90 dias”: 4.301 linhas/47 positivos no treino; 2.785 linhas/32 positivos no teste em três cortes. No holdout, o challenger obteve Average Precision **0,126** vs **0,0548** para as regras; Precision@10 média **26,7%** vs **13,3%**; Recall@10 média **27,9%** vs **12,6%**.

É uma única janela temporal de teste sobre base pequena e fictícia. O score do modelo não é probabilidade calibrada; as métricas não demonstram generalização para dados reais nem eficácia causal de retenção. Cancelamento de ponto é feature, não rótulo de churn completo.

## Recriar dados e treinar

A entrega portátil inclui os oito CSVs fictícios em `../datasets_pacote_alunos_v1/csv`; o XLSX original não é necessário para reconstruir a demonstração:

```bash
python build_snapshot.py \
  --source-dir ../datasets_pacote_alunos_v1/csv \
  --output data.json \
  --training-output training_snapshots.csv

python train_model.py
python make_deck.py
```

Se você também tiver o pacote XLSX original, pode recriar a pasta CSV primeiro:

```bash
python convert_xlsx_to_csv.py \
  --input-dir ../datasets_pacote_alunos_v1/dados \
  --output-dir ../datasets_pacote_alunos_v1/csv
```

Validação local do código e das rotas/conectores mockados:

```bash
python -m py_compile *.py tests/test_project.py
python -m unittest discover -s tests -v
```

Para uma execução manual do job integrado via CSV fictício:

```bash
python ingest_job.py --source-mode csv --source-dir ../datasets_pacote_alunos_v1/csv
```

Depois de configurar/autorizar os tenants, revisar os mapeamentos e homologar chamadas, o mesmo job aceita `--source-mode rest`; isso fará chamadas externas reais:

```bash
python ingest_job.py --source-mode rest
```

Para mantê-lo agendado no processo:

```bash
python ingest_job.py --daily --source-mode csv --source-dir ../datasets_pacote_alunos_v1/csv --hour 2
# Para usar REST homologado, substitua por --source-mode rest
```

O corte inclusivo do dataset fictício permanece `2026-08-31`. O job REST usa a data local do processo quando `--as-of`/`SNAPSHOT_AS_OF` não forem informados; para CSV externo, use `--data-origin external_csv --as-of YYYY-MM-DD`. O rótulo de origem e o corte são gravados no snapshot e mostrados no painel. A rotina diária atualiza features/snapshot. Para reconstruir o histórico e re-treinar o challenger em uma cadência revisada (não diariamente por padrão), acrescente `--retrain`. O job impede execuções concorrentes, grava `ingest_status.json` e mantém o snapshot anterior se o builder falhar. A publicação REST exige todas as oito fontes mapeadas.

Em produção, prefira um scheduler gerenciado (cron, Kubernetes CronJob ou equivalente), monitore `ingest_status.json` e configure a retenção/backup.

## Executar painel e API

```bash
pip install -r requirements.txt
uvicorn api:app --host 0.0.0.0 --port 8000
```

Em outro terminal:

```bash
API_URL=http://127.0.0.1:8000 streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

A prévia do painel é na porta 8501; a documentação da API fica em `/docs` na porta 8000.

## PostgreSQL e Docker Compose

O padrão local continua DuckDB. O perfil opcional PostgreSQL usa uma instância e credenciais **somente para demonstração local**; troque as credenciais antes de qualquer exposição:

```bash
docker compose --profile postgres up --build
```

Para ativar também o job diário em contêiner, configure `CSV_SOURCE_DIR_HOST` para um diretório CSV confiável e use o perfil `ingest`.

## Configuração de REST, webhooks e LLM

Copie `.env.example` para `.env` (arquivo ignorado pelo Git/Docker build) e configure os valores apenas no servidor. O código carrega `.env` automaticamente; em containers sem bind mount, injete as variáveis pela plataforma de deploy. Os clientes REST não fazem chamadas no startup. Para evitar JSON extenso em variáveis de ambiente, os valores `@rest_mappings/arquivo.json` carregam os arquivos de mapeamento relativos à raiz do projeto. `rest_mappings/*.example.json` são **modelos incompletos com placeholders**, não configurações prontas: substitua `UF_CRM_*_SUBSTITUIR`, `entityTypeId: 0` e os nomes de campos pelos IDs/nomes homologados no seu tenant. Proteja URLs de webhook Bitrix24 e credenciais fora do repositório.

O Bitrix24 requer método, parâmetros, paginação e `column_map` para cada uma das cinco fontes. O Omie usa mapeamento para os campos de clientes/contas a receber; o Zabbix usa `event.get`, expande `hosts`/tags e permite intervalo de tempo. Veja `REST_MAPPING.md` para o contrato canônico requerido pelo builder. A implementação tem testes unitários com respostas mockadas, **não foi chamada contra tenants reais** e ainda precisa de homologação de escopo, paginação, rate limit, volume e normalização. O endpoint `/conectores` não revela URL, token ou chave.

Para proteger clientes, riscos, timeline, ações, auditoria e inbox, configure `API_ACCESS_KEY` e envie o mesmo valor ao painel. Em ambiente local ela é opcional; em produção, use `APP_ENV=production` e uma chave aleatória de pelo menos 32 caracteres (a API falha no startup sem ela). O painel deve receber a mesma chave. Essa é uma proteção compartilhada básica para demonstração/intranet; não substitui SSO/OIDC, gestão de usuário, rotação, TLS e autorização por função em um deployment produtivo.

Para o receiver, configure `WEBHOOK_SECRET_BITRIX24`, `WEBHOOK_SECRET_OMIE` e/ou `WEBHOOK_SECRET_ZABBIX`. Envie o JSON assinado com `X-CX-Signature: sha256=<HMAC-SHA256 do corpo bruto>`. O receiver apenas registra inbox; ele não altera features ou score. O armazenamento do corpo bruto fica desativado por padrão (`WEBHOOK_STORE_RAW=false`).

A LLM é opcional; configure `LLM_BASE_URL`, `LLM_API_KEY` e `LLM_MODEL` para um endpoint OpenAI-compatible. Apenas fatos já calculados são enviados, sem nome/ID do cliente; a resposta é validada e não altera score, faixa ou playbook. Sem provedor configurado, o painel entrega resumo local baseado nas evidências.

## Limites ainda existentes

- Nenhuma conta/credencial real Bitrix24, Omie, Zabbix ou provedor LLM foi conectada nesta entrega; os clientes REST requerem mapeamento específico de cada instalação.
- O inbox webhook não substitui um consumidor de eventos normalizador.
- A calibração do modelo, backtests repetidos em novas janelas, avaliação de drift e impacto causal precisam de mais snapshots reais e revisão metodológica.
- Pseudonimização HMAC exige `PSEUDONYMIZATION_KEY` de segredo forte; esta base é fictícia. A utility existe, mas a política operacional precisa de aprovação do controlador/DPO.
- PostgreSQL, Docker Compose e o scheduler foram configurados no projeto, mas não executados neste ambiente porque Docker/servidor PostgreSQL não estão disponíveis.
- O deck foi gerado localmente; os resultados nele são os do backtest exploratório acima, não benchmarks de eficácia comercial.

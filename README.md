# Central Inteligente de Experiência do Cliente

Protótipo para antecipar pedidos de cancelamento nos próximos 90 dias a partir da data de corte **31/08/2026**. O projeto combina dados fictícios de Zabbix, Bitrix24 e Omie, calcula um score de risco por cliente e ponto e apresenta resultados em um painel Next.js.

Os dados usados são exclusivamente os arquivos fictícios de `data/raw/`. O projeto não faz chamadas reais às APIs externas.

## O que o projeto faz

1. Normaliza e valida as planilhas de Zabbix, Bitrix24 e Omie.
2. Relaciona empresas, pontos, chamados, títulos financeiros e incidentes.
3. Gera features temporais de 30, 60 e 90 dias sem vazamento de dados.
4. Treina modelos de risco para ponto e cliente com `scikit-learn`.
5. Calcula score, faixa de risco, perfil dominante, evidências e plano de ação.
6. Exporta os resultados em JSON para o painel web.
7. Simula o payload que poderia ser enviado ao Bitrix24 no futuro.

## Tecnologias

- Python 3.14 e `uv`
- pandas, NumPy, PyArrow e scikit-learn
- Next.js 16, React 19 e TypeScript
- Tailwind CSS 4 e Recharts

## Pré-requisitos

- Python 3.14
- `uv`
- Node.js 20 ou superior
- npm

## Início rápido

Escolha uma das opções abaixo. Os comandos devem ser executados a partir da raiz do projeto.

### Opção 1: Executar localmente

```bash
# Instalar as dependências Python
uv sync

# Gerar a auditoria, os dados intermediários e o motor de risco
uv run python -m pipeline.build_risk_engine

# Instalar as dependências e iniciar o frontend
cd app
npm install
npm run dev
```

Abra <http://localhost:3000>.

Para interromper o servidor local, pressione `Ctrl+C`.

### Opção 2: Build e execução com Docker

```bash
# Na raiz do projeto, buildar a imagem de produção
docker build -t interjato-churn-mvp:latest .

# Iniciar o container
docker run --rm --name interjato-churn-mvp \
  -p 127.0.0.1:3000:3000 interjato-churn-mvp:latest
```

Abra <http://localhost:3000>. Para interromper o container, pressione `Ctrl+C`; a opção `--rm` o remove ao encerrar.

## Execução completa por etapa

### 1. Auditoria e preparação dos dados

```bash
uv run python -m pipeline.auditoria_dados
```

Esse comando lê os arquivos de `data/raw/` e gera:

- Parquets normalizados em `data/interim/`.
- `data/interim/zabbix_incidentes.parquet`, com incidentes Zabbix pareados entre abertura e recuperação.
- `reports/01_auditoria_dados.md`, com cobertura de joins, datas e inconsistências.

### 2. Treinamento e geração do JSON

```bash
uv run python -m pipeline.build_risk_engine
```

Esse comando usa os dados intermediários e gera:

- `app/data/risk_snapshot.json`: snapshot atual de clientes, scores, perfis, ações e cenários.
- `app/data/risk_timeline.json`: eventos dos últimos 90 dias por cliente.
- `reports/02_modelo_risco.md`: desenho do modelo, métricas e distribuição dos scores.

Se `data/interim/zabbix_incidentes.parquet` não existir, o motor executa a auditoria automaticamente.

### 3. Frontend

```bash
cd app
npm run dev
```

Comandos disponíveis no frontend:

```bash
npm run dev       # Servidor de desenvolvimento
npm run build     # Build de produção
npm run start     # Servidor do build de produção
npm run typecheck # Verificação dos tipos TypeScript
```

Após `npm run build`, o servidor pode ser iniciado em outro terminal com:

```bash
cd app
npm run start
```

## Estrutura do projeto

```text
cruzamento_de_dados/
├── pyproject.toml             # Dependências e metadados Python
├── uv.lock                    # Versões bloqueadas das dependências Python
├── pipeline/
│   ├── common.py              # Carga, normalização, datas e chaves de join
│   ├── auditoria_dados.py     # Auditoria dos dados brutos e geração dos Parquets
│   └── build_risk_engine.py   # Features, modelos, score, timeline e artefatos JSON
├── data/
│   ├── raw/                   # Planilhas XLSX fictícias de origem
│   └── interim/               # Dados normalizados em Parquet
├── reports/
│   ├── 01_auditoria_dados.md  # Relatório da auditoria
│   └── 02_modelo_risco.md     # Relatório do modelo e métricas
└── app/
    ├── data/                  # JSON consumido pelo frontend
    ├── package.json           # Dependências e scripts Next.js
    └── src/
        ├── app/               # Páginas, layouts e API Routes
        ├── components/        # Componentes reutilizáveis e gráficos
        └── lib/               # Carga dos dados, filtros e tipos
```

## Arquitetura dos dados

```text
XLSX fictícios
  Zabbix + Bitrix24 + Omie
              │
              ▼
pipeline.common.py
  normalização de datas e chaves
              │
              ▼
pipeline/auditoria_dados.py
  validação de joins e incidentes pareados
              │
              ▼
Parquets em data/interim/
              │
              ▼
pipeline/build_risk_engine.py
  features 30/60/90d + modelos + explicação
              │
              ▼
app/data/risk_*.json
              │
              ▼
Next.js Server Components e API Routes
              │
              ▼
Painel web
```

O app Next.js lê os JSONs apenas no servidor. As páginas recebem recortes dos dados já preparados, e o navegador não recebe os arquivos JSON completos.

## Arquitetura do frontend

- `app/src/app/`: páginas e API Routes do Next.js App Router.
- `app/src/app/page.tsx`: painel executivo.
- `app/src/app/fila/page.tsx`: fila prioritária de clientes.
- `app/src/app/clientes/[id]/page.tsx`: raio-X de um cliente.
- `app/src/app/arquitetura/page.tsx`: arquitetura, payload simulada e cenário “e se”.
- `app/src/components/`: navegação, filtros, checklist, seletor de cliente e componentes visuais.
- `app/src/components/charts/`: gráficos de faixas, perfis e linha do tempo.
- `app/src/lib/data.ts`: leitura em cache dos JSONs, filtros, ranking e agregações.
- `app/src/lib/types.ts`: tipos dos dados consumidos pelo frontend.
- `app/src/lib/format.ts`: formatação de datas, moeda, porcentagem e números.

Os JSONs são recarregados automaticamente pelo servidor quando o arquivo em disco muda.

## Páginas

| Rota | Função |
|---|---|
| `/` | Painel executivo, KPIs, faixas de risco e prevenção NOC |
| `/admin/fila` | Fila priorizada de clientes com filtros e busca |
| `/admin/clientes/[id]` | Diagnóstico, evidências, checklist e linha do tempo |
| `/admin/arquitetura` | Fluxo de dados, modelo, payload e simulador |

## API somente leitura

| Rota | Função |
|---|---|
| `GET /api/resumo` | Resumo filtrado da carteira |
| `GET /api/clientes` | Lista paginada e ordenada de clientes |
| `GET /api/clientes/[id]` | Dados completos de um cliente |
| `GET /api/clientes/[id]/timeline` | Eventos dos últimos 90 dias |
| `GET /api/clientes/[id]/bitrix-payload` | Payload simulada para o Bitrix24 |

Exemplo:

```bash
curl "http://localhost:3000/api/resumo?empresa=EVOS&segmento=B2B"
curl "http://localhost:3000/api/clientes?ordem=score&dir=desc&pagina=1"
```

## Validação pré-demo

Execute os testes de integridade, anti-leakage, métricas e scoring sintético:

```bash
uv run pytest
```

Para medir a aplicação com limite de 1 GiB e 1 CPU, inicie uma instância isolada da imagem Docker buildada pela opção 2 do “Início rápido”:

```bash
docker run -d --name interjato-churn-mvp-test \
  --memory=1g --cpus=1 -p 127.0.0.1:3100:3000 interjato-churn-mvp:latest
uv run python tests/load_test.py \
  --base-url http://127.0.0.1:3100 \
  --container interjato-churn-mvp-test \
  --memory-limit-mib 1024 --duration 30 --users 10 30 50
docker stop interjato-churn-mvp-test
docker rm interjato-churn-mvp-test
```

O benchmark percorre a página inicial, a listagem filtrada, a API de listagem e páginas/API de detalhe de um cliente crítico. O resultado detalhado da validação pré-demo fica em `reports/03_validacao_modelo_e_carga.md`.

## Dados e regras importantes

- Data de corte: `2026-08-31 23:59:59` no fuso `America/Fortaleza`.
- O pipeline aplica normalização de CNPJ, etiquetas e IDs.
- Eventos Zabbix são pareados por `r_eventid`.
- O modelo considera features anteriores à data de cancelamento.
- Os perfis são: Técnico, Financeiro, Relacionamento e Misto.
- As faixas são: Verde, Amarelo, Vermelho e Vermelho Crítico.
- As integrações reais com Zabbix, Bitrix24 e Omie não estão implementadas nesta fase.

## Atualização de dados

Substitua ou atualize os XLSX em `data/raw/` e execute novamente:

```bash
uv run python -m pipeline.auditoria_dados
uv run python -m pipeline.build_risk_engine
```

Depois reinicie o frontend caso ele tenha sido iniciado antes da alteração dos JSONs.

## Problemas comuns

### `uv` não encontrado

Instale o gerenciador `uv` ou confira se ele está disponível no `PATH`.

### Dependências Python não correspondem ao ambiente

Na raiz do projeto, execute:

```bash
uv sync
```

### Arquivos JSON não encontrados

Gere os artefatos antes de iniciar o frontend:

```bash
uv run python -m pipeline.build_risk_engine
```

### Dependências do frontend não encontradas

Dentro de `app/`, execute:

```bash
npm install
```

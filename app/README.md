# Central de Experiência do Cliente — app

Next.js 16 (App Router) + TypeScript + Tailwind 4 + Recharts. Lê `data/risk_snapshot.json` e
`data/risk_timeline.json` **somente no servidor** (`src/lib/data.ts`, `server-only`); o navegador recebe
apenas recortes renderizados ou as respostas de `/api/*`. Na visão `/operacao`, o perfil Usuário
Operacional pode validar XLSX ou ZIP com XLSX no navegador; planilhas compatíveis são enviadas ao
servidor local e salvas em `data/raw/`. ZIPs são extraídos, nomes existentes nunca são sobrescritos,
e o snapshot não é recalculado automaticamente.
Para refletir os arquivos novos no painel, execute `uv run python -m pipeline.build_risk_engine` na raiz do projeto.

```bash
# 1. gerar/atualizar os dados (na raiz do projeto)
uv run python -m pipeline.build_risk_engine
# 2. rodar o app
cd app && npm install && npm run dev      # http://localhost:3000
```

| Rota | Visão |
|---|---|
| `/` | Painel Executivo (KPIs, faixas, perfil × faixa, Prevenção NOC) — filtros `empresa`, `segmento`, `perfil` |
| `/admin/fila` | Fila priorizada (ordem `score`/`valor`/`vigencia`/`prazo`, filtros + busca, 50 por página) |
| `/admin/clientes/[id]` | Raio-X: diagnóstico, checklist, linha do tempo 90d, saúde por ponto |
| `/admin/arquitetura?cliente=ID` | Fluxo de dados, payload Bitrix24 simulado, simulador "E se?" |
| `/operacao` | Fila operacional; validação e envio de XLSX/ZIP para `data/raw/`, apenas para o perfil operacional |
| `/api/operacao/planilhas` | Salva planilhas validadas em `data/raw/`; exige sessão operacional e recusa nomes duplicados |
| `/api/resumo`, `/api/clientes`, `/api/clientes/[id]`, `/api/clientes/[id]/timeline`, `/api/clientes/[id]/bitrix-payload` | APIs somente leitura |

Os dados são recarregados automaticamente quando o JSON muda no disco.

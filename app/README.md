# Central de Experiência do Cliente — app

Next.js 16 (App Router) + TypeScript + Tailwind 4 + Recharts. Lê `data/risk_snapshot.json` e
`data/risk_timeline.json` **somente no servidor** (`src/lib/data.ts`, `server-only`); o navegador recebe
apenas recortes renderizados ou as respostas de `/api/*`. Na visão `/operacao`, o perfil Usuário
Operacional também pode validar XLSX ou ZIP com XLSX no próprio navegador; esses arquivos não são
enviados ao servidor nem alteram o snapshot.

```bash
# 1. gerar/atualizar os dados (na raiz do projeto)
uv run python -m pipeline.build_risk_engine
# 2. rodar o app
cd app && npm install && npm run dev      # http://localhost:3000
```

| Rota | Visão |
|---|---|
| `/` | Painel Executivo (KPIs, faixas, perfil × faixa, Prevenção NOC) — filtros `empresa`, `segmento`, `perfil` |
| `/fila` | Fila priorizada (ordem `score`/`valor`/`vigencia`/`prazo`, filtros + busca, 50 por página) |
| `/clientes/[id]` | Raio-X: diagnóstico, checklist, linha do tempo 90d, saúde por ponto |
| `/arquitetura?cliente=ID` | Fluxo de dados, payload Bitrix24 simulado, simulador "E se?" |
| `/operacao` | Fila operacional; validação e prévia local de XLSX/ZIP para o perfil operacional |
| `/api/resumo`, `/api/clientes`, `/api/clientes/[id]`, `/api/clientes/[id]/timeline`, `/api/clientes/[id]/bitrix-payload` | API somente leitura |

Os dados são recarregados automaticamente quando o JSON muda no disco.

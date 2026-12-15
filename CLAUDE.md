# Projeto: Central Inteligente de Experiência do Cliente — Grupo Interjato

## Contexto e Objetivo
Protótipo navegável para antecipar pedidos de cancelamento (churn) nos próximos 3 meses a partir da data de corte (`2026-08-31`), cruzando monitoramento (Zabbix), CRM/suporte (Bitrix24) e financeiro (Omie).
- **Restrição LGPD:** Usar exclusivamente os dados fictícios em `data/raw/`. Não implementar chamadas reais para APIs externas do Bitrix24, Omie ou Zabbix nesta fase (apenas simular o payload de integração futura).

## Stack e Ferramentas
- **Python / Data Science:** Gerenciar dependências com `uv` (`pandas`, `openpyxl`, `scikit-learn`, `numpy`).
- **Frontend:** Next.js (App Router) + TypeScript + Tailwind CSS + Recharts + Lucide Icons, consumindo o arquivo estático `app/public/data/risk_snapshot.json` (ou `app/data/risk_snapshot.json`).

## Esquema de Dados (`data/raw/`) e Chaves de Join
1. `bitrix_empresas.xlsx` (ID, CNPJ, Razão Social, Segmento [B2B/B2G], Empresa do Contrato [EVOS/Mesotech], Status do Contrato, SLA Base)
2. `bitrix_pontos.xlsx` (ID, Nome do Ponto, `Cliente (ID da empresa)`, `Etiqueta`, Ponto Ativo, SLA em minutos, Ordem de Priorização, consumo de SLA por setor)
3. `bitrix_chamados_suporte.xlsx` (ID, Título, Etapa, `Cliente (ID da empresa)`, `Pontos (ID do ponto)`, Problema, Causa Raiz, `[Suporte] - Prazo (SLA)`, Data Criação, Data de fechamento, Escalonamento)
4. `bitrix_cancelamentos.xlsx` (ID, Etapa, `Cliente (ID da empresa)`, `[Cancelamento] - Tipo de cancelamento` ["Contrato completo" ou "Ponto(s) específico(s)"], `[Cancelamento] - Pontos`, Motivo, Criado em)
5. `bitrix_faturamento.xlsx` (ID, `Cliente (ID da empresa)`, Vigência Início, `Vigência Fim`, Competência, Data Vencimento, Quantidade de pontos, `Número NFCom`, `Valor Bruto da Nota`)
6. `omie_clientes.xlsx` (`codigo_cliente_omie`, `cnpj_cpf` -> **normalizar dígitos para ligar com `bitrix_empresas.CNPJ`**; ignorar fornecedores/clientes ausentes no Bitrix24)
7. `omie_contas_receber.xlsx` (`codigo_cliente_fornecedor` -> `omie_clientes.codigo_cliente_omie`, `numero_documento_fiscal` -> `bitrix_faturamento.Número NFCom`, data_emissao, data_vencimento, data_pagamento, valor_documento, status_titulo)
8. `zabbix_eventos.xlsx` (eventid, clock, value [1=abertura, 0=recuperação], acknowledged, name, severity [2..5], `r_eventid`, host_name, `tag_CODIGO_INTEGRACAO_PONTO_ACESSO` -> **liga com `bitrix_pontos.Etiqueta`**)

## Regras Críticas de Engenharia de Dados
- **Data de Corte:** `2026-08-31 23:59:59-03:00` (`America/Fortaleza`). Descartar ou sinalizar qualquer registro posterior.
- **Normalização de Datas:**
  - Bitrix24: ISO-8601 (`2026-08-15T14:30:00-03:00`)
  - Omie: `DD/MM/YYYY`
  - Zabbix: `clock` em Unix timestamp (segundos, UTC) -> converter para `-03:00`.
- **Pareamento Zabbix:** Ligar linhas `value = 1` com `value = 0` via `r_eventid == eventid`. Se `r_eventid == 0`, marcar como **incidente ativo em aberto na data de corte** e calcular duração até `2026-08-31 23:59:59-03:00`.
- **Sinais de Suporte:** Detectar reincidência quando `Título` termina com `"(Negócio repetido)"`. Detectar violação de SLA quando `Data de fechamento > [Suporte] - Prazo (SLA)` ou quando o chamado segue aberto após o prazo na data de corte.
- **Anti-Data Leakage:** Ao extrair features para o treino histórico com `bitrix_cancelamentos.xlsx`, usar exclusivamente eventos anteriores à data de `Criado em` do pedido de cancelamento.

## Modelo de Diagnóstico (3 Camadas + 4 Perfis)
Todo cliente ativo em `2026-08-31` deve receber:
1. **Score de Risco (0 a 100)** + faixa (`VERDE`, `AMARELO`, `VERMELHO`, `VERMELHO CRÍTICO`), calculado no nível do **Ponto** e agregado para o **Cliente** (capturando risco de cancelamento parcial e total).
2. **Perfil Dominante:**
   - **Técnico:** Peso majoritário de quedas/severidade Zabbix, incidentes abertos (`r_eventid=0`) ou consumo/estouro de SLA técnico.
   - **Financeiro:** Peso majoritário de títulos `ATRASADO` no Omie ou quebra de padrão de pontualidade (considerar diferença entre `B2B` e `B2G`).
   - **Relacionamento / Uso:** Peso majoritário de chamados com `"(Negócio repetido)"`, SLA descumprido ou visitas técnicas sem resolução.
   - **Misto / Crítico:** 2 ou mais fontes relevantes simultâneas (ou agravante de `Vigência Fim` próxima).
3. **Explicabilidade e Playbook:** Texto automático em linguagem natural listando evidências reais (Zabbix + Bitrix + Omie), interpretação do cenário e lista de ações práticas com **Dono** (`NOC`, `Comercial`, `Projetos`, `Financeiro`) e **Prazo**.

## Equipes e Mobilização Multi-Setor (100% Bitrix24)
- Donos das ações = frentes reais da Interjato (não usar "CS"/"Gestor de CS"):
  - **NOC (Operações):** incidentes, causa raiz, visitas técnicas, revisão de chamados.
  - **Comercial:** ponto focal de retenção (contato com o cliente, renovação, pedidos de cancelamento).
  - **Projetos:** reavaliação técnica da solução (rota, última milha, redundância, equipamento).
  - **Financeiro:** notificação e acompanhamento de títulos, crédito/abatimento por SLA.
- Todo cliente em risco (`AMARELO`, `VERMELHO`, `VERMELHO CRÍTICO`) gera alerta/payload no Bitrix24 notificando **os 4 setores simultaneamente**, com **SLA de triagem de 24 horas** a partir do corte e um **Setor Líder** por perfil:
  - Técnico agudo (incidente ativo no corte ou radar proativo) → NOC; Técnico crônico → Projetos.
  - Financeiro → Financeiro; Relacionamento → Comercial.
  - Misto → setor da fonte relevante de maior peso (Comercial segue como ponto focal de retenção).
- Clientes `VERDE` marcados pelo radar proativo recebem alerta **preventivo** (NOC líder + Comercial), mesma triagem de 24h.

## Radar de Atendimento Proativo
- Flag `atendimento_proativo: true` quando um ponto do cliente tem **≥ 3 alarmes Zabbix (ou incidente ativo no corte) e ≥ 1 chamado** nos **últimos 14 dias**. Independe do Omie (destacar quando não há atraso), para abordar o cliente antes de ele reclamar.

## Comunicação Proativa (canais integrados do Bitrix24)
- Para clientes com alerta, gerar rascunhos para **WhatsApp (API Oficial Meta, via Canal Aberto)**, **SMS (API)** e **E-mail (Google Workspace)**, personalizados com o ponto afetado e o status do NOC/Comercial.
- Contatos ficam como variáveis do CRM (`{{contato_principal}}`, `{{telefone_whatsapp}}`, `{{email_contato}}`); nenhuma mensagem é enviada nesta fase (envio depende de aprovação do Comercial).

## KPIs de Piloto (Painel Executivo)
- **Impacto do Piloto:** taxa de retenção configurável (ex.: 20%–40%) sobre os clientes em risco → cancelamentos evitados e MRR/ARR preservado, em duas leituras: direta (taxa × clientes/MRR em risco) e ajustada pela probabilidade do modelo.
- **Mapa de Dores Recorrentes:** chamados (Problema × Causa raiz) e alarmes Zabbix dos últimos 90 dias dos clientes em risco, com melhoria interna sugerida por causa raiz.

## Perfis de Acesso e Visões (`/login`)
- Sessão de demonstração em cookie assinado (`cx_sessao`, HMAC; segredo em `CX_SESSION_SECRET`), validada em `app/src/proxy.ts` (antigo middleware) e de novo nos layouts.
- **`admin` (CEO):** rotas do grupo `app/src/app/(admin)/` — painel executivo, fila, Raio-X, ROI do piloto, saúde do modelo e arquitetura; também pode abrir `/operacao`.
- **`operacional`:** só `/operacao` (telas adaptadas do protótipo `central_cx/`) e `/api/operacao/*`; demais páginas redirecionam para `/operacao` e demais APIs respondem 403.
- A visão operacional consome apenas `app/src/lib/adapters/cxAdapter.ts`: score/faixa, motivo resumido, ponto afetado, setor líder, SLA 24h e canais. Nunca expor probabilidades, contribuições/pesos, cenários ou métricas do modelo nessa visão.

## Estrutura de Pastas Esperada
- `data/raw/` — planilhas `.xlsx` originais (somente leitura)
- `pipeline/` — scripts Python de limpeza, validação, feature engineering e modelagem
- `reports/` — relatórios de auditoria e métricas do modelo em Markdown
- `app/` — aplicação web navegável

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
3. **Explicabilidade e Playbook:** Texto automático em linguagem natural listando evidências reais (Zabbix + Bitrix + Omie), interpretação do cenário e lista de ações práticas com **Dono** (`NOC`, `CS`, `Gestor de CS`, `Financeiro`) e **Prazo**.

## Estrutura de Pastas Esperada
- `data/raw/` — planilhas `.xlsx` originais (somente leitura)
- `pipeline/` — scripts Python de limpeza, validação, feature engineering e modelagem
- `reports/` — relatórios de auditoria e métricas do modelo em Markdown
- `app/` — aplicação web navegável

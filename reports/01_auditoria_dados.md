# Auditoria de Dados — Cruzamento Zabbix × Bitrix24 × Omie

_Gerado em 2026-12-14 11:36 por `pipeline/auditoria_dados.py`._  
**Data de corte:** `2026-08-31 23:59:59-0300` (`America/Fortaleza`). Fonte: somente `data/raw/*.xlsx` (dados fictícios).

## 1. Inventário das fontes

| Tabela | Linhas | Colunas |
|---|---|---|
| bitrix_empresas | 1000 | 24 |
| bitrix_pontos | 4579 | 22 |
| bitrix_chamados_suporte | 15831 | 18 |
| bitrix_cancelamentos | 138 | 15 |
| bitrix_faturamento | 21484 | 23 |
| omie_clientes | 1045 | 12 |
| omie_contas_receber | 21484 | 13 |
| zabbix_eventos | 192701 | 14 |

### 1.1 Unicidade de chaves

| Tabela | Chave | Nulos | Duplicados |
|---|---|---|---|
| bitrix_empresas | ID | 0 | 0 |
| bitrix_pontos | ID | 0 | 0 |
| bitrix_chamados_suporte | ID | 0 | 0 |
| bitrix_cancelamentos | ID | 0 | 0 |
| bitrix_faturamento | ID | 0 | 0 |
| omie_clientes | codigo_cliente_omie | 0 | 0 |
| omie_contas_receber | codigo_lancamento_omie | 0 | 0 |
| zabbix_eventos | eventid | 0 | 0 |
| bitrix_empresas | cnpj_norm | 0 | 0 |
| bitrix_pontos | etiqueta_norm | 0 | 0 |
| bitrix_faturamento | Número NFCom | 0 | 0 |
| omie_clientes | cnpj_norm | 0 | 0 |
| omie_contas_receber | numero_documento_fiscal | 0 | 0 |

## 2. Validação das chaves de join

Normalizações aplicadas: **CNPJ** → apenas dígitos (14) + validação de dígito verificador; **Etiqueta** / `tag_CODIGO_INTEGRACAO_PONTO_ACESSO` → `strip()` + caixa alta; **IDs** → inteiro.

### 2.1 Cobertura por relação

| Relação | Registros origem | Casados | Órfãos | Cobertura | Chaves distintas origem | Obs. |
|---|---|---|---|---|---|---|
| empresas.CNPJ → omie_clientes.cnpj_cpf | 1000 | 1000 | 0 | 100.00% | 1000 |  |
| omie_clientes.cnpj_cpf → empresas.CNPJ | 1045 | 1000 | 45 | 95.69% | 1045 | órfãos = cadastros só no Omie (ignorados) |
| pontos.Cliente → empresas.ID | 4579 | 4579 | 0 | 100.00% | 1000 |  |
| chamados.Cliente → empresas.ID | 15831 | 15831 | 0 | 100.00% | 997 |  |
| chamados.Ponto → pontos.ID | 15831 | 15831 | 0 | 100.00% | 4041 |  |
| cancelamentos.Cliente → empresas.ID | 138 | 138 | 0 | 100.00% | 123 |  |
| cancelamentos.Pontos (explodido) → pontos.ID | 345 | 345 | 0 | 100.00% | 345 |  |
| faturamento.Cliente → empresas.ID | 21484 | 21484 | 0 | 100.00% | 1000 |  |
| contas_receber.codigo_cliente → omie_clientes | 21484 | 21484 | 0 | 100.00% | 1000 |  |
| contas_receber.NF → faturamento.Número NFCom | 21484 | 21484 | 0 | 100.00% | 21484 |  |
| faturamento.NFCom → contas_receber.NF | 21484 | 21484 | 0 | 100.00% | 21484 | notas emitidas sem título no Omie |
| zabbix.tag_CODIGO_INTEGRACAO → pontos.Etiqueta | 192701 | 192701 | 0 | 100.00% | 4495 |  |

### 2.2 Cobertura por entidade

| Indicador | Todas (n=1000) | Ativas (n=920) |
|---|---|---|
| Empresas com cadastro no Omie | 1000 (100.00%) | 920 (100.00%) |
| Empresas com ≥1 ponto | 1000 (100.00%) | 920 (100.00%) |
| Empresas com ≥1 chamado | 997 (99.70%) | 919 (99.89%) |
| Empresas com ≥1 nota faturada | 1000 (100.00%) | 920 (100.00%) |
| Empresas com ≥1 título no Omie | 1000 (100.00%) | 920 (100.00%) |
| Empresas com ≥1 ponto monitorado no Zabbix | 995 (99.50%) | 916 (99.57%) |

| Indicador | Todos (n=4579) | Ativos (n=4245) |
|---|---|---|
| Pontos com eventos no Zabbix | 4495 (98.17%) | 4191 (98.73%) |
| Pontos com ≥1 chamado | 4041 (88.25%) | 3772 (88.86%) |

### 2.3 Consistência de atributos entre fontes

| Verificação | Avaliados | Consistentes | Taxa |
|---|---|---|---|
| CNPJ com dígito verificador válido (Bitrix) | 1000 | 1000 | 100.00% |
| CNPJ com dígito verificador válido (Omie) | 1045 | 1045 | 100.00% |
| Razão Social Bitrix = Omie (mesmo CNPJ) | 1000 | 1000 | 100.00% |
| Chamado: ponto pertence ao cliente informado | 15831 | 15831 | 100.00% |
| Cancelamento: ponto pertence ao cliente informado | 345 | 345 | 100.00% |
| Faturamento: CNPJ Faturamento = CNPJ da empresa | 21484 | 21484 | 100.00% |
| Título Omie: cliente (via CNPJ) = cliente da NFCom | 21484 | 21484 | 100.00% |
| Título Omie: valor_documento = Valor Bruto da Nota | 21484 | 21484 | 100.00% |
| Título Omie: data_vencimento = Data Vencimento Fatura | 21484 | 21484 | 100.00% |
| Zabbix: host_name = Nome do Ponto (por etiqueta) | 4495 | 4495 | 100.00% |
| Zabbix: host = 'CLI-' + Etiqueta | 4495 | 4495 | 100.00% |

**Cadastros apenas no Omie:** 45 CNPJs sem correspondência no Bitrix24 (23 inativos, 22 ativos) — possuem títulos em contas a receber: 0. Ignorados conforme regra do projeto.

**Pontos sem nenhum evento Zabbix:** 84 (54 ativos / 30 inativos). Ausência de evento não implica ausência de monitoramento — pode ser ponto estável; tratar como `sem_sinal_zabbix` e não como zero incidentes confirmados.

## 3. Normalização de datas e corte temporal

Todas as colunas de data foram convertidas para `datetime64[ns, America/Fortaleza]` (UTC−03:00, sem horário de verão):

- **Bitrix24** (ISO-8601 com offset) → `tz_convert('America/Fortaleza')`;
- **Omie / Faturamento** (`DD/MM/YYYY`) → meia-noite local em `America/Fortaleza`;
- **Zabbix** (`clock`, Unix UTC em segundos) → `to_datetime(unit='s', utc=True).tz_convert('America/Fortaleza')`.

| Tabela | Coluna | Formato origem | Preenchidos | Falhas parse | Offsets declarados | Mínimo | Máximo | > corte |
|---|---|---|---|---|---|---|---|---|
| bitrix_empresas | Criado em | ISO-8601 (Bitrix24) | 1000 | 0 | -03:00 (1000) | 2018-11-07 05:18:24-0300 | 2026-02-26 05:16:07-0300 | 0 |
| bitrix_pontos | Data Início Contrato | ISO-8601 (Bitrix24) | 4579 | 0 | -03:00 (4579) | 2019-01-01 16:43:51-0300 | 2026-06-29 12:30:38-0300 | 0 |
| bitrix_pontos | Data Fim Contrato | ISO-8601 (Bitrix24) | 334 | 0 | -03:00 (334) | 2024-10-10 18:21:21-0300 | 2026-08-25 16:37:14-0300 | 0 |
| bitrix_pontos | Criado em | ISO-8601 (Bitrix24) | 4579 | 0 | -03:00 (4579) | 2018-12-13 16:43:51-0300 | 2026-06-25 07:30:28-0300 | 0 |
| bitrix_chamados_suporte | [Suporte] - Prazo (SLA) | ISO-8601 (Bitrix24) | 15831 | 0 | -03:00 (15831) | 2024-09-01 04:13:54-0300 | 2026-09-03 04:13:50-0300 | 14 |
| bitrix_chamados_suporte | Data Criação do Ticket | ISO-8601 (Bitrix24) | 15831 | 0 | -03:00 (15831) | 2024-09-01 00:13:54-0300 | 2026-08-31 23:13:33-0300 | 0 |
| bitrix_chamados_suporte | Data de fechamento | ISO-8601 (Bitrix24) | 15820 | 0 | -03:00 (15820) | 2024-09-01 01:23:22-0300 | 2026-08-31 23:34:02-0300 | 0 |
| bitrix_cancelamentos | Criado em | ISO-8601 (Bitrix24) | 138 | 0 | -03:00 (138) | 2024-09-20 18:21:21-0300 | 2026-08-26 02:22:48-0300 | 0 |
| bitrix_cancelamentos | [Sugerido] Data efetiva da desativação | ISO-8601 (Bitrix24) | 132 | 0 | -03:00 (132) | 2024-10-10 18:21:21-0300 | 2026-08-25 16:37:14-0300 | 0 |
| bitrix_faturamento | Vigência Início | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2019-01-01 00:00:00-0300 | 2026-03-28 00:00:00-0300 | 0 |
| bitrix_faturamento | Vigência Fim | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-10-31 00:00:00-0300 | 2030-03-06 00:00:00-0300 | 7862 |
| bitrix_faturamento | Competência a Faturar | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-09-01 00:00:00-0300 | 2026-08-01 00:00:00-0300 | 0 |
| bitrix_faturamento | Data Vencimento Fatura | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-10-05 00:00:00-0300 | 2026-09-20 00:00:00-0300 | 926 |
| omie_contas_receber | data_emissao | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-09-02 00:00:00-0300 | 2026-08-05 00:00:00-0300 | 0 |
| omie_contas_receber | data_registro | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-09-02 00:00:00-0300 | 2026-08-05 00:00:00-0300 | 0 |
| omie_contas_receber | data_vencimento | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-10-05 00:00:00-0300 | 2026-09-20 00:00:00-0300 | 926 |
| omie_contas_receber | data_previsao | DD/MM/YYYY (Omie/Faturamento) | 21484 | 0 | n/a | 2024-10-05 00:00:00-0300 | 2026-09-20 00:00:00-0300 | 926 |
| omie_contas_receber | data_pagamento | DD/MM/YYYY (Omie/Faturamento) | 20347 | 0 | n/a | 2024-10-05 00:00:00-0300 | 2026-08-31 00:00:00-0300 | 0 |
| zabbix_eventos | clock | Unix UTC (Zabbix) | 192701 | 0 | n/a | 2024-09-01 00:08:46-0300 | 2026-08-31 23:56:55-0300 | 0 |

### 3.1 Registros com data posterior ao corte

Nenhum **evento observado** (criação de chamado, fechamento, evento Zabbix, emissão/pagamento de título, pedido de cancelamento) ocorre após o corte. As datas futuras encontradas são **datas programadas, conhecidas na data de corte**, e portanto são mantidas (não há vazamento):

- `chamados.[Suporte] - Prazo (SLA)`: 14 prazos após o corte — 7 de chamados ainda abertos, 7 já fechados antes do prazo (SLA ainda não vencido).
- `faturamento.Vigência Fim`: 7862 notas com vigência futura (fim de contrato programado; insumo para o agravante de renovação).
- `faturamento.Data Vencimento Fatura` / `contas_receber.data_vencimento` e `data_previsao`: 926 títulos emitidos até o corte com vencimento futuro (status `A VENCER`).

### 3.2 Sanidade temporal

| Verificação | Ocorrências | Base |
|---|---|---|
| Chamado fechado antes de ser criado | 0 | 15831 |
| Prazo SLA anterior à criação do chamado | 0 | 15831 |
| Título pago antes da emissão | 0 | 21484 |
| Vigência Fim < Vigência Início | 0 | 21484 |
| Ponto: Data Fim < Data Início do contrato | 17 | 4579 |
| Chamado aberto sem `Data de fechamento` (Etapa ≠ Resolvido) | 11 | 15831 |

**Pontos com datas invertidas (17):** todos `Ponto Ativo = não`; em 17 deles a `Data Fim Contrato` coincide com a data efetiva de desativação do pedido de cancelamento, e a `Data Início Contrato`/`Criado em` do ponto é **posterior** ao cancelamento — indício de recadastro/edição do ponto após a desativação. Não usar `Data Início Contrato` desses pontos para calcular tempo de casa; usar o primeiro evento observado (faturamento/Zabbix/chamado) como proxy.

### 3.3 Status dos títulos Omie reconstruído no corte

`status_titulo` é um campo de snapshot; para evitar vazamento ele foi recalculado a partir de `data_vencimento`/`data_pagamento` na data de corte:

| status_titulo (Omie) \ status no corte | A VENCER | ATRASADO | RECEBIDO |
|---|---|---|---|
| A VENCER | 926 | 0 | 0 |
| ATRASADO | 0 | 211 | 0 |
| RECEBIDO | 0 | 0 | 20347 |

Títulos recebidos com atraso (pagamento > vencimento): 11401 de 20347 (56.03%); atraso mediano entre os atrasados: 11 dias.

## 4. Pareamento Zabbix (`eventid` ↔ `r_eventid`)

| Verificação | Qtde |
|---|---|
| Eventos totais (≤ corte) | 192701 |
| Problemas (`value=1`) | 96353 |
| Recuperações (`value=0`) | 96348 |
| Problemas com `r_eventid` ≠ 0 | 96348 |
| … casados com uma recuperação existente | 96348 |
| … `r_eventid` apontando para evento inexistente | 0 |
| … recuperação em objectid diferente | 0 |
| … recuperação em etiqueta diferente | 0 |
| … recuperação anterior ao problema (duração negativa) | 0 |
| … recuperação após o corte (reaberto no corte) | 0 |
| `r_eventid` reutilizado por >1 problema | 0 |
| Recuperações órfãs (nenhum problema aponta para elas) | 0 |
| Recuperações com `r_eventid` ≠ 0 | 0 |
| Recuperações com `severity` ≠ 0 | 0 |
| **Incidentes abertos na data de corte (`r_eventid=0`)** | 5 |

Taxa de pareamento dos problemas com `r_eventid` ≠ 0: **100.00%**.

### 4.1 Incidentes ativos em aberto no corte

Duração calculada até `2026-08-31 23:59:59-03:00`.

| eventid | início | name | severity | etiqueta | host_name | Ponto Ativo | duração (min) |
|---|---|---|---|---|---|---|---|
| 12257392 | 2026-08-31 21:04:03-0300 | Perda de pacotes acima de 5% | 3 | 9IGD53KF | Instituto de Previdência Pedra Mansa - Almoxarifado 01 | sim | 175.9 |
| 12257567 | 2026-08-31 21:24:11-0300 | Latência alta acima de 100ms | 2 | OQ967Y48 | Consórcio Intermunicipal Pedra Serena - Estação Elevatória 19 | sim | 155.8 |
| 12257881 | 2026-08-31 22:51:40-0300 | Perda de pacotes acima de 5% | 3 | LK3TNO75 | Logística Terra Viva - Filial 02 | sim | 68.3 |
| 12258195 | 2026-08-31 23:50:26-0300 | Latência alta acima de 100ms | 2 | QC1I2YZO | Delegacia Regional Estrela Verde - Escola 11 | sim | 9.6 |
| 12258217 | 2026-08-31 23:56:09-0300 | Perda de pacotes acima de 5% | 3 | 8UNXER9D | Secretaria de Educação Lagoa Firme - Estação Elevatória 11 | sim | 3.8 |

### 4.2 Duração dos incidentes fechados por trigger/severidade

| Trigger | Severidade | incidentes | Duração mediana (min) | P90 (min) | Máx (min) |
|---|---|---|---|---|---|
| Indisponibilidade do ponto | 5 | 32009 | 30.2 | 126.1 | 3,261.4 |
| Latência alta acima de 100ms | 2 | 25926 | 18.7 | 77.8 | 1,424.2 |
| Oscilação de link (flapping) | 4 | 14417 | 19.0 | 79.3 | 1,088.0 |
| Perda de pacotes acima de 5% | 3 | 23996 | 18.7 | 78.2 | 1,541.2 |

Taxa de reconhecimento (`acknowledged=1`) por severidade: sev 2: 59.8%, sev 3: 60.3%, sev 4: 60.5%, sev 5: 59.6%.

Problemas Zabbix registrados **após a `Data Fim Contrato`** do ponto: 0 em 0 pontos (devem ser excluídos das features desses pontos).

## 5. Estatísticas de cancelamentos

- **Pedidos:** 138 (2024-09-20 → 2026-08-26), **123 clientes distintos** de 1000 (12.30%).
- **Pontos envolvidos:** 345 (345 distintos).
- **Receita mensal impactada (sugerida):** R$ 926.597,23 (mediana por pedido R$ 3.606,85).
- **Pedidos ainda em andamento** (Etapa ≠ Finalizado): 6.

### Por tipo de cancelamento

| [Cancelamento] - Tipo de cancelamento | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| Contrato completo | 80 | 80 | 287 | R$ 763.786,95 | 58.00 |
| Ponto(s) específico(s) | 58 | 58 | 58 | R$ 162.810,28 | 42.00 |

### Por etapa

| Etapa | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| Finalizado | 132 | 118 | 334 | R$ 894.546,29 | 95.70 |
| Desativação NOC | 2 | 2 | 2 | R$ 5.859,37 | 1.40 |
| Aguardando aceite do cliente | 1 | 1 | 1 | R$ 3.350,63 | 0.70 |
| Financeiro: faturamento proporcional | 1 | 1 | 6 | R$ 16.007,94 | 0.70 |
| Solicitação recebida | 1 | 1 | 1 | R$ 3.609,91 | 0.70 |
| Suporte | 1 | 1 | 1 | R$ 3.223,09 | 0.70 |

### Por categoria do motivo

| [Sugerido] Categoria do motivo | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| Encerramento da unidade | 49 | 48 | 69 | R$ 185.366,81 | 35.50 |
| Instabilidade / qualidade do serviço | 32 | 25 | 90 | R$ 256.929,50 | 23.20 |
| Preço | 24 | 19 | 94 | R$ 248.632,39 | 17.40 |
| Comunicação | 16 | 16 | 56 | R$ 140.161,92 | 11.60 |
| Atendimento | 12 | 11 | 25 | R$ 67.333,32 | 8.70 |
| Fim de contrato / licitação | 5 | 4 | 11 | R$ 28.173,29 | 3.60 |

### Por segmento

| Segmento da Empresa | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| B2G | 76 | 69 | 187 | R$ 464.139,95 | 55.10 |
| B2B | 62 | 54 | 158 | R$ 462.457,28 | 44.90 |

### Por empresa do contrato

| Empresa do Contrato | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| Interjato Serviços - IS | 108 | 96 | 278 | R$ 738.880,54 | 78.30 |
| Mesotech | 30 | 27 | 67 | R$ 187.716,69 | 21.70 |

### Por área de atuação

| Área de atuação Empresa | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| Governo | 32 | 29 | 93 | R$ 225.573,54 | 23.20 |
| Energia | 21 | 17 | 54 | R$ 154.631,99 | 15.20 |
| Educação | 17 | 16 | 42 | R$ 110.673,60 | 12.30 |
| Segurança Pública | 16 | 13 | 46 | R$ 116.453,10 | 11.60 |
| Indústria | 15 | 11 | 28 | R$ 78.303,14 | 10.90 |
| Saúde | 12 | 12 | 19 | R$ 54.478,60 | 8.70 |
| Justiça | 10 | 10 | 12 | R$ 31.810,72 | 7.20 |
| Logística | 8 | 8 | 38 | R$ 116.363,23 | 5.80 |
| Varejo | 7 | 7 | 13 | R$ 38.309,31 | 5.10 |

### Por SLA base do contrato

| SLA Base | Pedidos | Clientes | Pontos | Valor | % pedidos |
|---|---|---|---|---|---|
| 8h | 51 | 46 | 110 | R$ 314.297,23 | 37.00 |
| 24h | 46 | 40 | 109 | R$ 284.064,83 | 33.30 |
| 4h | 41 | 37 | 126 | R$ 328.235,17 | 29.70 |

### Taxa de cancelamento por segmento (janela completa)

| Segmento | Base de clientes | Clientes c/ pedido | Clientes c/ cancelamento total | Taxa qualquer pedido | Taxa cancelamento total |
|---|---|---|---|---|---|
| B2B | 302 | 54 | 45 | 17.88% | 14.90% |
| B2G | 698 | 69 | 35 | 9.89% | 5.01% |

### Motivos declarados (top 10)

| [Cancelamento] - Motivo do cancelamento | [Sugerido] Categoria do motivo | Pedidos |
|---|---|---|
| A unidade será desativada. | Encerramento da unidade | 19 |
| Mudança de endereço para local fora da cobertura. | Encerramento da unidade | 18 |
| Link oscilando e lento com frequência. | Instabilidade / qualidade do serviço | 13 |
| Encerramento das atividades neste local. | Encerramento da unidade | 12 |
| Corte de orçamento, precisamos reduzir custos. | Preço | 11 |
| Muitas interrupções, mesmo após vários chamados. | Instabilidade / qualidade do serviço | 8 |
| Quedas frequentes no link nos últimos meses. | Instabilidade / qualidade do serviço | 8 |
| O valor ficou acima do que podemos pagar. | Preço | 7 |
| Não fomos avisados sobre manutenções. | Comunicação | 6 |
| Chamados ficam muito tempo sem retorno. | Atendimento | 6 |

### Série mensal de pedidos (por `Criado em`)

| Mês | Contrato completo | Ponto(s) específico(s) | Total |
|---|---|---|---|
| 2024-09 | 0 | 2 | 2 |
| 2024-10 | 0 | 3 | 3 |
| 2024-11 | 0 | 3 | 3 |
| 2024-12 | 3 | 4 | 7 |
| 2025-01 | 2 | 1 | 3 |
| 2025-02 | 6 | 3 | 9 |
| 2025-03 | 6 | 1 | 7 |
| 2025-04 | 3 | 1 | 4 |
| 2025-05 | 3 | 2 | 5 |
| 2025-06 | 4 | 1 | 5 |
| 2025-07 | 6 | 2 | 8 |
| 2025-08 | 4 | 0 | 4 |
| 2025-09 | 3 | 2 | 5 |
| 2025-10 | 4 | 6 | 10 |
| 2025-11 | 4 | 0 | 4 |
| 2025-12 | 5 | 5 | 10 |
| 2026-01 | 6 | 3 | 9 |
| 2026-02 | 5 | 3 | 8 |
| 2026-03 | 2 | 4 | 6 |
| 2026-04 | 3 | 1 | 4 |
| 2026-05 | 2 | 3 | 5 |
| 2026-06 | 3 | 1 | 4 |
| 2026-07 | 5 | 4 | 9 |
| 2026-08 | 1 | 3 | 4 |

### Distribuição de pontos por pedido e prazo de desativação

| [Cancelamento] - Tipo de cancelamento | Pontos/pedido (média) | Pontos/pedido (máx) | Lead time desativação mediano (d) | Lead time mín (d) | Lead time máx (d) |
|---|---|---|---|---|---|
| Contrato completo | 3.6 | 20 | 29.5 | 20.0 | 44.0 |
| Ponto(s) específico(s) | 1.0 | 1 | 31.0 | 20.0 | 44.0 |

### Consistência cancelamentos × cadastro

| Verificação | Resultado |
|---|---|
| Clientes com `Contrato completo` = empresas `Status do Contrato = Cancelada` | sim |
| Clientes com >1 pedido | 15 |
| … dos quais começaram parcial e terminaram em contrato completo | 15 |
| Pontos em pedidos finalizados marcados `Ponto Ativo = não` | 334 / 334 |
| Pontos inativos sem pedido de cancelamento | 0 |
| Pontos ativos em empresas `Cancelada` | 7 |
| Chamados abertos após a desativação do ponto | 0 |
| Notas com competência após desativação do contrato completo | 0 |

Os 7 pontos ativos em empresas `Cancelada` pertencem a 2 clientes cujo pedido de contrato completo ainda está em andamento (Desativação NOC: 1, Financeiro: faturamento proporcional: 1) — o cadastro já reflete o cancelamento, a desativação técnica não. **Esses clientes já pediram cancelamento e devem ser excluídos da base de scoring de clientes ativos.**

Pedidos em andamento no corte: 6 (Ponto(s) específico(s): 4, Contrato completo: 2) — clientes: 2011, 4304, 4658, 4706, 6349, 6366.

### Histórico observável antes de cada pedido (para treino sem vazamento)

As fontes de eventos (Zabbix, chamados, Omie) começam em `2024-09-01`. Para cada pedido, as features devem usar apenas eventos com timestamp `< Criado em`. Janela de histórico disponível por pedido:

| Histórico | Pedidos |
|---|---|
| < 90 d | 8 |
| 90–179 d | 18 |
| 180–364 d | 34 |
| ≥ 365 d | 78 |

Pontos cancelados com ≥1 problema Zabbix nos 90 dias anteriores ao pedido: 278 de 345 (80.58%); mediana 3 problemas/ponto.

## 6. Conclusões e próximos passos

1. **Integridade referencial:** todas as relações exigidas (CNPJ, Etiqueta, IDs Bitrix, NFCom) estão íntegras — ver §2.1; as únicas sobras são cadastros exclusivos do Omie (ignorados) e pontos sem eventos Zabbix.
2. **Datas:** sem falhas de parse; todo evento observado é ≤ corte. Datas futuras são programadas (prazos SLA, vigências, vencimentos) e podem ser usadas como features.
3. **Zabbix:** pareamento 1:1 completo; incidentes em aberto recebem duração até o corte.
4. **Financeiro:** usar `status_no_corte` (recalculado) em vez de `status_titulo` do snapshot.
5. **Cadastro de pontos:** 17 pontos têm `Data Início Contrato` posterior ao próprio cancelamento — não confiar nessa data para tempo de casa.
6. **Base de scoring:** excluir clientes `Cancelada` e clientes com pedido de contrato completo em andamento; clientes com pedido parcial em andamento seguem na base, mas sinalizados.
7. **Cancelamentos:** amostra pequena (dezenas de eventos positivos) — preferir modelo simples/regras calibradas e validação temporal; pedidos com < 90 dias de histórico devem ser sinalizados no treino.

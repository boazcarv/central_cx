# Formato dos dados

## Pacote oficial dos alunos

O modo `xlsx` lê `data/alunos/dados/*.xlsx`, seguindo o formato do pacote
`datasets_pacote_alunos_v1.zip`. Os nomes das fontes são mantidos em suas planilhas originais
e os conectores fazem a tradução para o modelo canônico.

## Exportações (data/raw)

Os nomes de campo seguem o que cada API devolve. Todos os arquivos são CSV com cabeçalho.

### bitrix24/empresas.csv (`crm.company.list`)
| Campo | Exemplo | Observação |
|---|---|---|
| ID | 1001 | chave do cliente em todo o sistema |
| TITLE | BrisaTec Logística Ltda | nome fictício |
| INDUSTRY | Conectividade | segmento |
| ADDRESS_CITY | Natal | |
| UF_CRM_EMPRESA_GRUPO | EVOS | EVOS, Mesotech, Zaori Data, Gotiva, Instituto Affare |
| UF_CRM_TIPO_CLIENTE | Público | Público ou Privado |
| UF_CRM_INICIO_CONTRATO | 2023-05-01T00:00:00-03:00 | ISO 8601 com fuso |
| UF_CRM_PRAZO_MESES | 12 | ciclo de renovação |
| UF_CRM_MENSALIDADE | 1500.00\|BRL | campo monetário do Bitrix24 |

### bitrix24/chamados.csv (`crm.item.list`, processo inteligente)
id, title, companyId, ufCrmPontoHost, ufCrmCategoria, ufCrmPrioridade, ufCrmCanal, createdTime,
ufCrmFechadoEm (vazio = aberto), stageId, ufCrmReaberto (Y/N), ufCrmCsat (1 a 5, vazio = sem resposta)

### bitrix24/cancelamentos.csv (`crm.deal.list`, funil "Cancelamentos")
ID, TITLE, COMPANY_ID, CATEGORY_ID, STAGE_ID, DATE_CREATE (data do pedido), UF_CRM_MOTIVO_CANCELAMENTO, SOURCE_ID

### omie/clientes.csv (`ListarClientes`)
codigo_cliente_omie, codigo_cliente_integracao (= ID no Bitrix24), razao_social, cnpj_cpf (mascarado), cidade

### omie/contas_receber.csv (`ListarContasReceber`)
codigo_lancamento_omie, codigo_cliente_fornecedor (código Omie), data_emissao, data_vencimento,
valor_documento, status_titulo (RECEBIDO, ATRASADO, A VENCER), data_recebimento. Datas em dd/mm/aaaa.

### zabbix/hosts.csv (`host.get` com tags)
hostid, host, name, tag_cliente (= ID no Bitrix24), tag_tipo, tag_empresa

### zabbix/problemas.csv (`event.get`)
eventid, hostid, name, severity (3 Média, 4 Alta, 5 Desastre), clock e r_clock (Unix UTC; r_clock = 0 se ainda aberto).
Nomes com "down", "offline" ou "indisponível" contam como **queda**; os demais, como **instabilidade**.

## Modelo canônico (banco)

| Tabela | Campos |
|---|---|
| clientes | cliente_id, nome, empresa_grupo, segmento, tipo, cidade, inicio_contrato, prazo_meses, mensalidade |
| pontos | ponto_id, cliente_id, nome, tipo, host |
| quedas | evento_id, ponto_id, cliente_id, descricao, tipo, severidade, inicio, fim |
| chamados | chamado_id, cliente_id, ponto_host, categoria, prioridade, canal, aberto_em, fechado_em, reaberto, csat |
| pagamentos | fatura_id, cliente_id, emissao, vencimento, valor, pago_em |
| cancelamentos | cancelamento_id, cliente_id, solicitado_em, motivo, canal |

Saídas do pipeline: `features_atuais`, `notas_atuais` (nota, faixa, motivo, fatores, ação), `evolucao_notas`,
`regras_calibradas`, `coeficientes` e `documentos` (métricas e metadados em JSON).

## Gabarito (data/gabarito)

`cancelamentos_futuros.csv`: quem a simulação faz cancelar nos 60 dias depois da data de corte. Fica fora da base
e só é usado na validação cega.

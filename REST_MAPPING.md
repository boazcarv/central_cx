# Contrato de mapeamento REST → snapshot canônico

O builder `build_snapshot.py` consome oito tabelas com os nomes e cabeçalhos do pacote fictício. Cada adaptador REST renomeia campos da resposta para esses cabeçalhos; não há inferência automática de equivalência semântica. Os arquivos `rest_mappings/*.example.json` são esqueletos, com IDs de campo substituíveis e `entityTypeId: 0`; **não funcionam sem edição por tenant**.

## Colunas essenciais

| Fonte lógica | Cabeçalhos que o builder exige | Observações de integração |
|---|---|---|
| `bitrix_empresas` | `ID`, `Nome da empresa` ou `Nome Fantasia`, `CNPJ`, `Status do Contrato`, `Criado em`, `Tipo de contrato`, `Segmento da Empresa` | `ID` precisa ser a chave usada pelas fontes Bitrix. `CNPJ` é normalizado para dígitos e associado ao `cnpj_cpf` do Omie. |
| `bitrix_pontos` | `ID`, `Cliente (ID da empresa)`, `Nome do Ponto`, `Etiqueta`, `Data Início Contrato`, `Data Fim Contrato` | A `Etiqueta` deve corresponder ao tag do evento Zabbix usado como identificador do ponto. Datas de início/fim devem ser ISO-8601 aceito pelo pandas. |
| `bitrix_chamados_suporte` | `Cliente (ID da empresa)`, `Data Criação do Ticket`, `Data de fechamento`, `Título`, `[Suporte] - Prazo (SLA)` | Datas ISO-8601; fechamento vazio significa chamado aberto. `Título` também detecta o marcador de chamado repetido da regra demonstrativa. |
| `bitrix_cancelamentos` | `Cliente (ID da empresa)`, `Criado em`, `[Cancelamento] - Tipo de cancelamento` | Valores do tipo devem distinguir exatamente `Contrato completo` de `Ponto(s) específico(s)` para preservar as definições do benchmark. |
| `bitrix_faturamento` | `Cliente (ID da empresa)`, `Competência a Faturar`, `Valor Bruto da Nota` | Competência no formato de data suportado pelo parser `dayfirst=True`. |
| `omie_clientes` | `codigo_cliente_omie`, `cnpj_cpf` | O CNPJ liga Omie a Bitrix; os dois campos precisam ser consistentes. |
| `omie_contas_receber` | `codigo_cliente_fornecedor`, `data_vencimento`, `data_pagamento`, `valor_documento` | Datas devem seguir o formato `dd/mm/aaaa` do CSV de referência; título sem pagamento permanece aberto. |
| `zabbix_eventos` | `eventid`, `clock`, `value`, `severity`, `r_eventid`, `name`, `tag_CODIGO_INTEGRACAO_PONTO_ACESSO` | `clock` é Unix epoch em segundos; `value=1` representa início e `value=0` recuperação no cálculo atual. `r_eventid` deve referenciar o evento de recuperação. |

Campos adicionais usados na tela ou enriquecimento podem ser mantidos, por exemplo `Nome Fantasia`, `Razão Social`, `Área de atuação Empresa`, `Município`, `UF`, `SLA Base`, `Etapa`, `Nome do Ponto` e `host_name`. Campos ausentes nos opcionais aparecem vazios; campos essenciais devem ser validados antes de qualquer ingestão real.

## Configuração Bitrix24

`BITRIX24_TABLES_JSON` aceita JSON inline ou `@caminho/arquivo.json` relativo à pasta `central_cx_demo`. Cada fonte precisa de `method`, `params`, opcionalmente `items_key` e `max_pages`, e de um `column_map` de **nome retornado → cabeçalho canônico**. A integração de empresas usa um método CRM; pontos, chamados, cancelamentos e faturamento normalmente dependem de Smart Processes (`crm.item.list`) e de IDs/campos `UF_CRM_*` próprios do portal. No arquivo de exemplo:

- troque `entityTypeId: 0` pelos IDs reais de cada Smart Process;
- substitua cada `UF_CRM_*_SUBSTITUIR` pelos nomes de campo efetivamente retornados;
- confirme se lista vem em `result.items` (`items_key: items`) ou em `result`;
- ajuste campos de seleção, filtros, etapas e paginação segundo permissões e limites da conta.

A URL de webhook de entrada do Bitrix contém um segredo no próprio caminho. Trate-a como credencial, não a registre em logs nem a inclua em relatórios.

## Limites relevantes

- `export_sources.py --mode rest` busca **todas** as oito tabelas antes de chamar o builder. Se alguma fonte vier vazia, a publicação é interrompida para evitar substituir o snapshot por uma base vazia.
- A implementação ainda não oferece checkpoints/cursor persistente, deduplicação incremental, backoff/rate-limit sofisticado ou reprocessamento de falhas por fonte. Zabbix pode gerar volume elevado: configure `ZABBIX_TIME_FROM`, `ZABBIX_TIME_TILL`, `ZABBIX_PAGE_SIZE` e `ZABBIX_MAX_PAGES` e valide a janela com o responsável pelo monitoramento.
- Não existe processamento automático da inbox de webhooks para atualizar features. O caminho de snapshot por REST é uma leitura completa, sujeita a limites do tenant.
- `ingest_job.py --source-mode rest` grava a origem como `rest_api` e usa a data local do processo como corte inclusivo, a menos que `--as-of`/`SNAPSHOT_AS_OF` seja especificado. A tela marca os dados como não homologados, e os pesos do scorecard/challenger não passam a ser válidos para o tenant automaticamente.
- Antes de usar dados reais, valide permissões mínimas, timezone, moeda, status de eventos/títulos, chaves de junção e política de retenção/privacidade com os donos dos sistemas e o DPO. Testes mockados atestam parsing/contratos, não autenticação nem semântica de um tenant real.

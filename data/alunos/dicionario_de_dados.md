# Dicionário de dados

Todos os valores são fictícios. Cada tabela é uma planilha Excel (.xlsx) com uma aba.

## bitrix_empresas.xlsx: cadastro de clientes (Bitrix24 › CRM › Empresas)

| Coluna | Descrição |
|---|---|
| ID | Identificador da empresa no Bitrix24 |
| Nome da empresa / Razão Social / Nome Fantasia | Nome do cliente |
| CNPJ | CNPJ (fictício, com dígitos válidos). Chave para ligar com o Omie |
| Tipo de empresa | Sempre "Cliente" nesta base |
| Área de atuação Empresa | Governo, Saúde, Educação, Energia, Varejo etc. |
| Cadastrado por | Empresa do grupo que trouxe o cliente (EVOS ou Mesotech) |
| Estágio do Cliente | Estágio no funil |
| Segmento da Empresa | B2G (governo) ou B2B (privado) |
| Ordem de Priorização (Suporte) | Prioridade no atendimento (1 = mais alta). Vazio = sem prioridade definida |
| Status do Contrato | Ativa ou Cancelada na data de corte |
| Empresa do Contrato | Empresa do grupo que tem o contrato |
| Tipo de contrato | Público ou Privado |
| SLA Base | Prazo de atendimento contratado |
| Capacidade Máxima de Pontos | Limite de pontos previsto no contrato |
| Situação Cadastral / Natureza Jurídica / Porte | Dados da Receita Federal |
| Município / UF / Código IBGE Município | Endereço da sede (códigos IBGE ilustrativos) |
| Colaboradores | Faixa de número de funcionários |
| Criado em | Data de cadastro no Bitrix24 |

## bitrix_pontos.xlsx: pontos de cada cliente (Bitrix24 › SPA Pontos Ativos)

Cada ponto é uma instalação do cliente (uma escola, uma subestação, uma loja etc.).

| Coluna | Descrição |
|---|---|
| ID | Identificador do ponto |
| Nome do Ponto | Nome da instalação |
| Cliente (ID da empresa) | ID do cliente em `bitrix_empresas` |
| Endereço do Ponto / Bairro / Município do Ponto / UF do Ponto / Código IBGE / Estado / Região | Localização |
| Ponto Ativo | sim / não na data de corte |
| SLA (Em minutos) | Prazo de atendimento do ponto |
| Ordem de Priorização (Ponto) | Prioridade do ponto (1 = mais alta) |
| Etiqueta | Código único do ponto. **Chave para ligar com o Zabbix** |
| Tipo de Contrato | Público ou Privado |
| Data Início Contrato / Data Fim Contrato | Ativação e, se houver, desativação do ponto |
| Tipo de Cobrança do Ponto | Periodicidade da cobrança |
| SLA - Suporte Técnico / SLA - NOC / SLA - I&M Manutenção | Minutos acumulados de atendimento por setor (consumo de SLA) |
| Criado em | Data de cadastro |

## bitrix_chamados_suporte.xlsx: chamados (Bitrix24 › pipeline)

| Coluna | Descrição |
|---|---|
| ID | Identificador do chamado |
| Título | Termina com "(Negócio repetido)" quando o cliente já tinha chamado parecido aberto recentemente |
| Protocolo | Número do protocolo (AAAAMMDD + sequência do dia) |
| Etapa | Novo, Fila de Atendimento, Em Atendimento, Pendente com Terceiros/Cliente ou Resolvido |
| Cliente (ID da empresa) / Pontos (ID do ponto) / Município | Quem abriu e qual ponto |
| [Suporte] - Tipo de solicitação | Tipo do pedido |
| [Suporte] - Problema | Indisponibilidade, Lentidão, Perda de pacotes, Oscilação, Configuração, Dúvida / informação |
| [Suporte] - Causa Raiz | Causa identificada (preenchida ao resolver) |
| [Suporte] - Prazo (SLA) | Data e hora limite para resolver. Se `Data de fechamento` > prazo, o SLA foi descumprido |
| Atendente | Analista responsável |
| Data Criação do Ticket / Data de fechamento | Abertura e resolução. Fechamento vazio = ainda aberto na data de corte |
| [Suporte] Escalonamento | Suporte, NOC, NOI (equipe de campo) ou Projetos |
| Status de conclusão da visita / Feedback da visita / [Manutenção EVOS] - Técnico Responsável | Preenchidos quando houve visita técnica (NOI) |

## bitrix_cancelamentos.xlsx: pedidos de cancelamento (Bitrix24 › SPA Solicitações › Cancelamento)

| Coluna | Descrição |
|---|---|
| ID | Identificador da solicitação |
| Etapa | Etapa do fluxo (Solicitação recebida … Finalizado) |
| Cliente (ID da empresa) | Cliente que pediu |
| [Cancelamento] - Protocolo | CANC-ANO-SEQUÊNCIA |
| [Cancelamento] - Tipo de cancelamento | "Contrato completo" ou "Ponto(s) específico(s)" |
| [Cancelamento] - Pontos | IDs dos pontos cancelados, separados por `;` |
| [Cancelamento] - Pontos informados pelo cliente | Nomes dos pontos, como o cliente escreveu |
| [Cancelamento] - Motivo do cancelamento | Texto livre do cliente |
| [Cancelamento] - Nome / Email / Telefone Solicitante | Contato (fictício) |
| Criado em | Data da solicitação |
| [Sugerido] Categoria do motivo | Motivo padronizado (campo proposto) |
| [Sugerido] Data efetiva da desativação | Quando o serviço foi desligado (campo proposto) |
| [Sugerido] Valor mensal impactado | Receita mensal perdida, em R$ (campo proposto) |

## bitrix_faturamento.xlsx: faturamento mensal (Bitrix24 › SPA Faturamento)

| Coluna | Descrição |
|---|---|
| ID | Identificador do registro |
| Cliente (ID da empresa) / Nome Destinatário / CNPJ Faturamento | Cliente faturado |
| Tipo Assinante | Órgão Público ou Comercial |
| Município / UF / Código IBGE | Local de faturamento |
| Empresa Emitente | Empresa do grupo que emite a nota |
| Vigência Início / Vigência Fim | Período do contrato. **Contrato perto do fim também é um sinal a observar** |
| Periodicidade / Condição de pagamento | Regras de cobrança |
| Competência a Faturar | Mês faturado |
| Data Vencimento Fatura | Vencimento |
| Quantidade de pontos faturados | Pontos ativos naquele mês |
| Tipo Envio / Tipo Serviço | Como a nota é enviada e tipo do serviço |
| Número NFCom / Mensagem SEFAZ / Código SEFAZ | Dados da nota fiscal de comunicação |
| Valor Bruto da Nota | Valor faturado no mês, em R$ |
| Etapa | Etapa do faturamento |

## omie_clientes.xlsx: cadastro no financeiro (Omie › ListarClientes)

| Coluna | Descrição |
|---|---|
| codigo_cliente_omie | Identificador do cliente no Omie |
| codigo_cliente_integracao | Código de integração (vazio nesta base) |
| razao_social / nome_fantasia | Nome |
| cnpj_cpf | CNPJ. **Chave para ligar com o Bitrix24** |
| cidade / cidade_ibge / estado | Localização |
| pessoa_fisica / exterior / bloquear_faturamento / inativo | Indicadores S/N |

O Omie também tem cadastros que não existem no Bitrix24 (fornecedores e clientes antigos), como na vida real.

## omie_contas_receber.xlsx: títulos a receber (Omie › ListarContasReceber)

| Coluna | Descrição |
|---|---|
| codigo_lancamento_omie | Identificador do título |
| codigo_cliente_fornecedor | Cliente (igual ao `codigo_cliente_omie`) |
| data_emissao / data_registro | Emissão do título |
| data_vencimento / data_previsao | Vencimento |
| valor_documento | Valor em R$ |
| status_titulo | RECEBIDO, ATRASADO ou A VENCER na data de corte |
| numero_parcela | Parcela |
| numero_documento_fiscal | Número da NFCom (liga com `bitrix_faturamento`) |
| codigo_categoria / codigo_tipo_documento | Classificação financeira |
| data_pagamento | Data em que o cliente pagou. Vazio = não pago até a data de corte |

## zabbix_eventos.xlsx: monitoramento (Zabbix › event.get)

| Coluna | Descrição |
|---|---|
| eventid | Identificador do evento |
| source / object | Origem do evento (0 = trigger) |
| objectid | Trigger que gerou o evento |
| clock | Data e hora em Unix timestamp (segundos, UTC) |
| value | 1 = problema começou · 0 = problema resolvido |
| acknowledged | 1 se a equipe do NOC reconheceu o problema |
| ns | Nanossegundos (sempre 0 aqui) |
| name | Tipo do problema (indisponibilidade, perda de pacotes, latência, oscilação) |
| severity | 2 = atenção · 3 = média · 4 = alta · 5 = desastre (0 nas linhas de recuperação) |
| r_eventid | Na linha do problema: `eventid` da recuperação. 0 = sem recuperação até a data de corte |
| host / host_name | Equipamento monitorado e nome do ponto |
| tag_CODIGO_INTEGRACAO_PONTO_ACESSO | Etiqueta do ponto. **Chave para ligar com `bitrix_pontos.Etiqueta`** |

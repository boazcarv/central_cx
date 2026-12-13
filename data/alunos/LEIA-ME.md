# Desafio Grupo Interjato: Central Inteligente de Experiência do Cliente

Obrigado pela sua participação. :)

A base de dados do desafio **"Central Inteligente de Experiência do Cliente: antecipando o cancelamento"**, do Conecta Talentos (IFRN).

> **Todos os dados são fictícios.** Os nomes de clientes, CNPJs, etiquetas, valores, pessoas e eventos foram gerados. Os **campos** seguem a mesma estrutura dos sistemas que o grupo usa no dia a dia (Bitrix24, Omie e Zabbix), para que a solução de vocês possa, no futuro, ser ligada aos dados reais (Ambiente de produção).

## O que vocês têm em mãos:

Dois anos de histórico, de **01/09/2024 a 31/08/2026** (data de corte), com 1.000 clientes, cerca de 4.600 pontos, 15.800 chamados, 21.500 faturas e 190 mil eventos de monitoramento.

Algumas empresas já cancelaram dentro desse período, e isso está registrado em `bitrix_cancelamentos.xlsx`. A pergunta do desafio é:

**Entre os clientes que ainda estão ativos em 31/08/2026, quais têm mais risco de pedir cancelamento nos próximos três meses, por quê, e o que o Suporte e o Comercial deveriam fazer?**

## Os arquivos

| Arquivo | Sistema de origem | O que tem |
|---|---|---|
| `bitrix_empresas.xlsx` | Bitrix24 (CRM) | Cadastro dos clientes |
| `bitrix_pontos.xlsx` | Bitrix24 (SPA Pontos Ativos) | Cada instalação (ponto) de cada cliente |
| `bitrix_chamados_suporte.xlsx` | Bitrix24 (pipeline Suporte Técnico) | Chamados abertos pelos clientes ou pelo monitoramento |
| `bitrix_cancelamentos.xlsx` | Bitrix24 (SPA Solicitações › Cancelamento) | Pedidos de cancelamento de contrato ou de pontos |
| `bitrix_faturamento.xlsx` | Bitrix24 (SPA Faturamento) | Faturamento mensal por cliente |
| `omie_clientes.xlsx` | Omie (ERP) | Cadastro de clientes no financeiro |
| `omie_contas_receber.xlsx` | Omie (ERP) | Títulos (boletos e notas) a receber e pagamentos |
| `zabbix_eventos.xlsx` | Zabbix (monitoramento) | Problemas e recuperações em cada ponto |

O significado de cada coluna está em `dicionario_de_dados.md`.

## Como as tabelas se ligam:

```
zabbix_eventos.tag_CODIGO_INTEGRACAO_PONTO_ACESSO ──► bitrix_pontos.Etiqueta
bitrix_pontos."Cliente (ID da empresa)"           ──► bitrix_empresas.ID
bitrix_chamados_suporte."Pontos (ID do ponto)"    ──► bitrix_pontos.ID
bitrix_chamados_suporte."Cliente (ID da empresa)" ──► bitrix_empresas.ID
bitrix_cancelamentos."Cliente (ID da empresa)"    ──► bitrix_empresas.ID
bitrix_faturamento."Cliente (ID da empresa)"      ──► bitrix_empresas.ID
omie_contas_receber.codigo_cliente_fornecedor     ──► omie_clientes.codigo_cliente_omie
omie_clientes.cnpj_cpf                            ──► bitrix_empresas.CNPJ
```

O financeiro (Omie) **não** tem o ID do Bitrix24: a ligação é feita pelo **CNPJ**, como acontece na vida real.

## Detalhes que fazem parte do desafio

- **Cada sistema usa um formato de data:**
  - Bitrix24: `2026-08-15T14:30:00-03:00`
  - Omie: `15/08/2026`
  - Zabbix: `clock` em Unix timestamp (segundos, UTC)
- **No Zabbix, cada problema tem duas linhas:** a abertura (`value = 1`) e a recuperação (`value = 0`). A linha de abertura aponta para a recuperação pelo campo `r_eventid`, e a duração sai da diferença entre os dois `clock`. Se `r_eventid = 0`, o problema ainda não tinha sido resolvido na data de corte.

- **Nem todo sinal ruim vira cancelamento,** e nem todo cancelamento dá sinal. Alguns clientes cancelam por motivos que os dados não mostram, como o fechamento de uma unidade.
- **Campos com o prefixo `[Sugerido]`** ainda não existem no sistema real. São propostas de campos novos para o fluxo de cancelamento.

## Entregáveis

- Protótipo navegável com nota de risco por cliente, painel de clientes em risco e ação sugerida.
- Slide Deck com o processo criativo, os benchmarks e as referências usadas.

## Liberdade para as equipes

- Vocês podem usar outras APIs e fontes de dados públicas, como dados de clima, do IBGE ou modelos de IA, para enriquecer a solução.
- A tecnologia é livre: usem as linguagens e ferramentas que preferirem.
- Expliquem na apresentação quais fontes externas usaram e por quê.


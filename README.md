# Central Inteligente de Experiência do Cliente

Protótipo para o desafio **"Central Inteligente de Experiência do Cliente: antecipando o cancelamento"**
(Conecta Talentos · IFRN · proponente Grupo Interjato).

Cruza quedas e instabilidades (Zabbix), chamados e cancelamentos (Bitrix24) e pagamentos (Omie) para dar a
cada cliente uma **nota de risco de 0 a 100**, o **motivo** e a **ação sugerida**, antes de o pedido de
cancelamento chegar.

- Protótipo navegável: https://claude.ai/artifact/EHavtHxzH6ziBmhUN8dPN9
- Quadro com o desenho e a arquitetura: https://claude.ai/artifact/7MwPfcdtYhmaDkS2ncQuxf

> Todos os dados são fictícios, gerados por simulação (LGPD). Nenhum dado real de cliente foi usado.
> O pacote oficial do desafio está em `data/alunos/dados` e é carregado automaticamente pelo modo `xlsx`
> em `config/fontes.yaml`. Também são dados fictícios.

## Resultado na base fictícia

Backtest no tempo: treino com fotos mensais até jun/2026, teste em ago, set e out/2026 (~480 clientes ativos por mês).

| Abordagem | AUC | Lista mensal (5% dos clientes) achou | Vezes melhor que o acaso |
|---|---|---|---|
| Só regras | 0,78 | 12 de 28 cancelamentos | 8,6× |
| Só modelo | 0,82 | 13 de 28 | 9,3× |
| **Híbrido** | **0,83** | **14 de 28** | **10×** |

- **Faixas:** 19% dos clientes em risco alto cancelaram em 60 dias, contra 2,5% no médio e 0,7% no baixo.
- **Motivo:** o motivo apontado bateu com o declarado em 12 de 16 casos. Outros 4 declararam motivos que
  nenhum sistema mostra (ex.: encerramento das atividades).
- **Validação cega:** dos 10 clientes que cancelam *depois* da data de corte (guardados fora da base), 9 já
  estavam em risco alto ou médio.

A base é pequena. Os números servem para mostrar que o método funciona, não como previsão de desempenho na base real.

## Como rodar

```bash
pip install -r requirements.txt
make dados        # gera data/raw (exportações) e data/gabarito
make pipeline     # extrai, valida, treina, pontua -> data/central_cx.duckdb
make testes       # 17 testes
make api          # http://localhost:8000/docs
make painel       # http://localhost:8501
make prototipo    # versão estática navegável em http://localhost:8080
```

Sem `make`: use `PYTHONPATH=src python -m central_cx.pipeline` e assim por diante. Com Docker: `docker compose up`
(o painel consome a API, como em produção).

## Arquitetura

```
 Bitrix24 ─┐                                                     ┌─> API REST (FastAPI) ─> Painel (Streamlit)
 Omie ─────┼─> Conectores ─> Modelo canônico ─> Features ─> Nota ┤                        └─> Bitrix24: criar tarefa (futuro)
 Zabbix ───┘   (CSV hoje,     (validação,       (30/60/90  híbrida└─> Protótipo estático
               API amanhã)     LGPD)             dias)     + motivo + playbook
```

| Peça | Arquivo | O que faz |
|---|---|---|
| Conectores | `src/central_cx/connectors/` | Um por sistema. O **Transporte** busca os registros (CSV ou API); o **Conector** traduz os campos. Os CSVs usam os mesmos nomes de campo das APIs, então trocar a fonte não muda a tradução. |
| Modelo canônico | `canonico.py` | Tipos, campos obrigatórios, duplicados e registros sem cliente conhecido. Gera um relatório de qualidade. |
| Features | `features.py` | Só usa o que aconteceu antes da data de referência: sem vazamento, mesma função para treino e para hoje. |
| Regras | `regras.py` + `config/modelo.yaml` | 14 regras com pesos (soma 100). Os limites vêm de percentis da base, então se recalibram com a base real. |
| Modelo | `modelo.py` | Regressão logística com sinais esperados: se uma variável aprender o sinal contrário, sai do modelo, para a explicação nunca dizer "risco porque tem poucas quedas". |
| Nota e motivo | `pontuacao.py` | Nota = 50% regras + 50% modelo. Cada nota se divide entre os sinais (a soma das partes é a própria nota); a categoria que mais soma é o motivo. |
| Ação | `playbooks.py` + `config/playbooks.yaml` | Ação, responsável, prazo e passos por motivo. Atraso de órgão público vai para checagem de empenho, não cobrança. |
| Validação | `avaliacao.py` | Backtest no tempo, comparação regras × modelo × híbrido, acerto do motivo e validação cega. |
| Banco | `armazenamento.py` | DuckDB em arquivo único, gravado de forma atômica. Ações registradas ficam num SQLite à parte. Em produção: PostgreSQL. |
| API | `api.py` | `/clientes`, `/clientes/{id}/risco`, `/clientes/{id}/linha-do-tempo`, `/clientes/{id}/acoes`, `/metricas`, `/modelo`. |
| Painel | `dashboard/app.py` | Lista com filtros, ficha do cliente e página "Como a nota funciona". Usa a API se `CX_API_URL` estiver definido. |

## Quando chegar a base fictícia oficial

1. Coloque os arquivos em `data/raw/bitrix24`, `data/raw/omie` e `data/raw/zabbix`.
2. Se os nomes de coluna forem diferentes, ajuste só as funções `_mapear_*` do conector correspondente.
3. Rode `make pipeline`. Os limites das regras e o modelo se recalibram sozinhos.
4. Se a base trouxer poucos cancelamentos, aumente `pesos_nota.regras` em `config/modelo.yaml`: as regras dependem menos de histórico.

O formato de cada arquivo está em [`docs/dados.md`](docs/dados.md).

## Ligar nos sistemas reais

Em `config/fontes.yaml`, troque `modo: csv` por `modo: api` e defina as variáveis de ambiente
`BITRIX24_WEBHOOK_URL`, `OMIE_APP_KEY`, `OMIE_APP_SECRET`, `ZABBIX_URL` e `ZABBIX_API_TOKEN`.
Os transportes de API (`Bitrix24Api`, `OmieApi`, `ZabbixApi`) já fazem paginação e autenticação e estão
testados com respostas simuladas. Antes de ligar, confirme com o time do Interjato:

- os IDs do processo inteligente de chamados e do funil de cancelamentos no Bitrix24;
- os nomes dos campos personalizados (`UF_CRM_*`, `ufCrm*`);
- de onde vem a data de pagamento no Omie (baixas do título);
- a tag do Zabbix que liga cada host ao cliente (aqui, `cliente` = ID da empresa no Bitrix24).

## Decisões e limites

- **Horizonte de 60 dias:** tempo para o Suporte e o Comercial agirem; configurável.
- **Público × privado:** órgão público paga mais tarde por causa do empenho. A tolerância de atraso é 30 dias
  para público e 5 para privado, e o sinal financeiro usa o atraso *acima do habitual do próprio cliente*.
- **A nota é um índice de risco relativo**, não uma probabilidade. A página do modelo mostra quanto cada faixa
  cancelou de fato na validação.
- **Simulação:** o gerador (`simulador.py`) cria episódios escondidos de problema técnico, atrito no atendimento e
  aperto financeiro, que deixam rastros nos três sistemas e aumentam a chance de cancelamento. Na base real, a força
  desses sinais pode ser outra; por isso o backtest roda a cada execução.

# Validação do Modelo de Risco e Carga — MVP Interjato

**Data da validação:** 15/12/2026  
**Data de corte dos dados:** `2026-08-31T23:59:59-03:00` (`America/Fortaleza`)  
**Escopo:** apenas dados fictícios locais em `data/raw/`; nenhuma API externa foi chamada.

## Parecer executivo

**Aprovado condicionalmente para uma demo assistida com até 10 usuários concorrentes.** A suíte passou, as faixas ordenam corretamente o risco observado no holdout e as rotas responderam com 100% de HTTP 200 nos três cenários. A memória não é gargalo: o pico foi 170,8 MiB de 1 GiB (16,7%).

Há duas ressalvas:

1. O modelo de cliente tem calibração praticamente igual ao preditor constante da taxa-base e ROC-AUC moderada. O score é útil para priorização, mas não deve ser apresentado como previsão precisa nem acionar automação sem revisão humana.
2. O container fica limitado por CPU. Com 30 e 50 usuários em ciclo contínuo, p95 chegou a 2,05 s e 3,21 s, respectivamente. Se a demo exigir mais de 10 usuários simultâneos, o resultado não está aprovado sem ajuste de capacidade e nova medição.

Os limites abaixo são critérios operacionais adotados para esta validação — não havia SLA de demo previamente definido:

- Modelo: ROC-AUC > 0,5; Average Precision acima da prevalência; Lift top 10% > 1; Brier comparado com o baseline constante `p × (1-p)`; lifts das faixas ordenados, com Vermelho/Amarelo acima de 1 e Verde abaixo de 1.
- Demo a 10 usuários: 100% de HTTP 200, p95 ≤ 1 s, p99 ≤ 1,5 s e memória < 80% do limite. CPU < 80% é o objetivo de folga operacional, não um requisito bloqueador para apresentação.

## Frente 1 — Suíte do modelo e integridade

### Integridade de dados e anti-leakage

* **O QUÊ foi feito:** Criada a suíte `tests/test_risk_engine.py`. Ela verifica clientes ativos contra status de contrato cancelado e pedidos completos finalizados anteriores ao corte; valida scores, probabilidades, contribuições finitos e perfis permitidos; e reexecuta a regra de perfil com as contribuições e sinais publicados. Também injeta eventos posteriores a uma data de snapshot e confirma que não alteram features de Zabbix, Bitrix24, Omie ou pedidos, embora o pedido futuro permaneça corretamente no rótulo de churn.
* **COMO foi feito:**
  * *Tipo:* teste de integridade do snapshot e teste temporal anti-leakage com fixtures sintéticas sobre `feat_pontos`, `feat_financeiro`, `feat_contexto` e `rotulos`.
  * *Parâmetros:* snapshot com 920 clientes ativos e 4.234 pontos; corte `2026-08-31 23:59:59-03:00`. Nenhum dos 80 contratos marcados Cancelada nem dos 78 clientes com pedido completo finalizado aparece entre os ativos publicados.
  * *Comando reproduzível:* `uv run pytest`
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* um snapshot válido não pode manter como ativo um contrato encerrado, nem incluir eventos posteriores ao instante de previsão. A separação entre features e rótulo permite testar que informação futura pode definir o alvo sem contaminar as features.
  * *Significado prático:* esses invariantes passaram. Não há NaN/Inf nos campos de score, probabilidade ou contribuição; os perfis são válidos e reproduzem a regra do motor.
  * *Limitação:* contribuições são diferenças de log-odds ao neutralizar grupos, não parcelas matematicamente aditivas. Por isso, “bater com o perfil” foi testado pela regra de fontes relevantes, sinais observados e agravantes usada pelo motor (incluindo a exceção de Misto), e não por uma soma ingênua dos log-odds.

### Métricas preditivas e calibração

* **O QUÊ foi feito:** Os testes validam ROC-AUC, Average Precision, Brier e Lift top 10% dos modelos de cliente e ponto, além do agregado de cliente. O relatório do holdout também foi usado para calcular o Lift de cada faixa.
* **COMO foi feito:**
  * *Tipo:* validação temporal já gerada pelo pipeline, com snapshots de treino até 2025-10 e teste de 2026-01 a 2026-06; leitura dos resultados do snapshot e do relatório detalhado, cuja precisão de Brier é superior à do JSON.
  * *Parâmetros:* holdout de 5.571 cliente-mês (103 positivos; prevalência 1,85%) e 24.899 ponto-mês (216 positivos; prevalência 0,87%). O agregado de cliente usa os mesmos 5.571 exemplos e 103 positivos.
  * *Comando reproduzível:* `uv run pytest`; para regenerar os artefatos e métricas do holdout: `uv run python -m pipeline.build_risk_engine`.
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* ROC-AUC mede ordenação global, mas pode parecer alta em classe rara. Average Precision (PR-AUC) é mais informativa para encontrar cancelamentos e tem como referência a prevalência. Brier mede erro quadrático das probabilidades e foi comparado com o preditor constante da taxa-base. Lift por faixa traduz a ordenação em eficiência de priorização.
  * *Significado prático:* os valores observados foram:

| Nível/modelo escolhido | Teste / positivos | Taxa-base | ROC-AUC | Average Precision | Brier | Brier baseline | Lift top 10% |
|---|---:|---:|---:|---:|---:|---:|---:|
| Cliente — Logistic Regression | 5.571 / 103 | 1,85% | 0,6704 | 0,0868 | 0,01815 | 0,018147 | 3,40× |
| Ponto — HistGradientBoosting | 24.899 / 216 | 0,87% | 0,7858 | 0,1974 | 0,00770 | 0,008600 | 4,77× |
| Agregado cliente | 5.571 / 103 | 1,85% | 0,6789 | 0,1091 | 0,01781 | 0,018147 | 3,50× |

  * *Significado prático das faixas:* no holdout, VERMELHO CRÍTICO teve 19 pedidos em 77 exemplos (24,7%; Lift 13,35×); VERMELHO, 12/208 (5,8%; 3,12×); AMARELO, 16/606 (2,6%; 1,43×); VERDE, 56/4.680 (1,2%; 0,65×). A ordem é monotônica e as faixas de ação ficam acima da taxa-base.
  * *Critério e ressalva:* os testes exigem discriminação melhor que acaso, AP/Lift acima da base e faixas ordenadas. O Brier do modelo de cliente é praticamente igual ao baseline constante — cerca de 0,000003 pior — e passa apenas dentro da tolerância explícita de 0,0001; ponto e agregado ficam abaixo do baseline. Assim, a capacidade de ranking é mais convincente que a calibração probabilística, sobretudo para cliente. Há somente 103 positivos cliente no holdout e não foram calculados intervalos de confiança, ECE ou curva de calibração por probabilidades médias.

### Testes metamórficos / estresse sintético

* **O QUÊ foi feito:** Foram injetados vetores sintéticos de features na previsão do modelo de cliente treinado com os 19 snapshots históricos. O Cliente Bomba reúne incidentes abertos e recorrentes, chamados repetidos/SLA violado e títulos em atraso há 60 dias; o Cliente Perfeito tem zero incidentes, chamados e atraso financeiro.
* **COMO foi feito:**
  * *Tipo:* teste metamórfico dos estágios reais `predict_proba`, `score_de`, `faixa_de`, `contribuicoes` e `classificar_perfil`; comparação direcional entre os dois casos.
  * *Resultado:* Bomba → VERMELHO CRÍTICO e perfil Misto; Perfeito → VERDE; risco previsto do Bomba maior que o do Perfeito.
  * *Comando reproduzível:* `uv run pytest`
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* além da integridade dos dados observados, casos-limite verificam se sinais adversos combinados elevam score/perfil e se a ausência de sinais não gera falso alerta alto.
  * *Significado prático:* o comportamento extremo esperado foi confirmado. A carga sintética atua no vetor de features do modelo; não é uma simulação de ponta a ponta de novos XLSX nem uma garantia de resultado para todo cliente real.

### Consistência de explicabilidade

* **O QUÊ foi feito:** O teste percorre os 920 clientes e confere os números nas interpretações e evidências Zabbix, Bitrix24 e Omie contra os campos de métricas e detalhes do cliente no JSON: incidentes/severidade/duração/pontos afetados, chamados/reincidências/SLA/visitas, títulos/valor/atraso e taxas de pontualidade.
* **COMO foi feito:**
  * *Tipo:* validação automatizada de conteúdo e de formatação por fonte, usando os formatadores de moeda, porcentagem, duração e números do pipeline.
  * *Comando reproduzível:* `uv run pytest`
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* uma explicação que não corresponde aos dados publicados reduz confiança e pode orientar a ação errada. Comparar a saída textual com o JSON é mais rigoroso que verificar apenas a presença de palavras.
  * *Significado prático:* foi encontrada e corrigida uma divergência de arredondamento na probabilidade da interpretação: o texto usava o valor bruto, enquanto o JSON publica quatro casas decimais. O pipeline agora gera a interpretação usando a mesma precisão publicada.

**Resultado da suíte:** `5 passed` em 23,94 s (`uv run pytest`), Python 3.14.10 / pytest 9.2.0.

## Frente 2 — Docker e carga HTTP

### Build e execução conteinerizada

* **O QUÊ foi feito:** Validada a imagem multi-stage `interjato-churn-mvp:test`: etapa Python com `uv` gera snapshot/timeline e etapa `node:22-slim` compila e executa Next.js. O `.dockerignore` mantém dados JSON locais fora do contexto para serem regenerados no build e exclui testes/relatórios auxiliares.
* **COMO foi feito:**
  * *Tipo:* build real e inicialização de produção; container isolado com `--memory=1g --cpus=1`, confirmado por `docker inspect` (1.073.741.824 bytes e 1.000.000.000 NanoCPUs).
  * *Comandos reproduzíveis:* `docker build -t interjato-churn-mvp:test .` e `docker run -d --name interjato-churn-mvp-test --memory=1g --cpus=1 -p 127.0.0.1:3100:3000 interjato-churn-mvp:test`.
  * *Verificação:* build de produção Next.js concluído; página inicial, listagem filtrada, API de listagem, página de detalhe e API de detalhe responderam 200.
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* build multi-stage prova que o motor Python gera os artefatos que o Next consome e evita exigir Python na imagem final. Os limites tornam o benchmark comparável ao orçamento de recursos pedido.
  * *Significado prático:* o build inicial expôs três problemas corrigidos: o stage Python estava em 3.12 embora `uv.lock` exija Python ≥3.14; a geração de relatório dependia de `reports/`, excluída do contexto Docker; e o runner não tinha `app/public/`. O stage Python agora cria `reports/` e o estágio web cria `public/`; a imagem final foi construída com sucesso.
  * *Observação:* `docker image inspect` reportou aproximadamente 1,10 GB para a imagem local; isso não corresponde à memória residente do container.

### Carga concorrente nas rotas

* **O QUÊ foi feito:** Criado `tests/load_test.py` com `asyncio` e `urllib`, exercitando página inicial, listagem com filtros, API paginada e páginas/API de detalhe do cliente crítico 1074. Foram coletadas taxa HTTP 200, latência média, p95/p99 e picos do container.
* **COMO foi feito:**
  * *Tipo:* teste de carga HTTP de 30 s por cenário, em ciclo contínuo e com respostas lidas integralmente; pico amostrado pelo comando `docker stats --no-stream`.
  * *Parâmetros e ambiente:* 10, 30 e 50 usuários concorrentes; container Node 22, 1 CPU e 1 GiB; porta local `127.0.0.1:3100`. Foram capturadas 15/15/16 amostras de `docker stats` durante os cenários.
  * *Comando reproduzível:* `uv run python tests/load_test.py --base-url http://127.0.0.1:3100 --container interjato-churn-mvp-test --memory-limit-mib 1024 --duration 30 --users 10 30 50`.
* **POR QUÊ foi feito assim:**
  * *Justificativa técnica:* a média sozinha oculta caudas de espera; p95 e p99 revelam contenção percebida pelos usuários. Taxa 200 detecta falhas funcionais, enquanto CPU e memória distinguem saturação de processamento de pressão de memória.
  * *Critério operacional:* para a demo de até 10 usuários, meta de 100% 200, p95 ≤1 s, p99 ≤1,5 s e memória <80% do limite. Em todos os cenários, a taxa HTTP foi 100% e não houve erro de transporte.
  * *Significado prático:* a latência cresce e a CPU satura; a memória mantém ampla folga. A carga é um benchmark sintético sem pausa entre requests, portanto tende a ser mais intensa que uma audiência apenas assistindo, mas evidencia a capacidade limitada do container.

| Usuários | Requisições / 30 s | Sucesso HTTP | Média | p95 | p99 | Pico CPU | Pico memória / limite | Req/s aprox. |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 10 | 529 | 100% (529/529) | 569 ms | 978 ms | 1.280 ms | 106,06% | 166,5 MiB / 1 GiB (16,3%) | 17,6 |
| 30 | 609 | 100% (609/609) | 1.533 ms | 2.046 ms | 2.281 ms | 109,40% | 168,6 MiB / 1 GiB (16,5%) | 20,3 |
| 50 | 619 | 100% (619/619) | 2.539 ms | 3.208 ms | 3.422 ms | 107,70% | 170,8 MiB / 1 GiB (16,7%) | 20,6 |

O pico de CPU acima de 100% deve ser lido como saturação de aproximadamente um vCPU, com variação da janela de amostragem do Docker; não como capacidade adicional sustentada. O número de requisições por segundo quase deixa de crescer de 30 para 50 usuários enquanto a cauda p95 piora em cerca de 57%, evidência de fila/contenção. Para uma demo com mais de 10 pessoas interagindo, testar primeiro com 2 vCPUs ou reduzir trabalho SSR e repetir o benchmark.

## Frente 3 — Conclusão e reprodução

**Decisão:** demo assistida aprovada condicionalmente até 10 usuários concorrentes; não aprovada para afirmar calibração forte nem para carga sustentada de 30–50 usuários no limite atual. Manter revisão humana das recomendações de risco. Ajustar CPU/caminho SSR e validar novamente se a apresentação tiver audiência interativa maior.

Comandos de reprodução, a partir da raiz:

```bash
uv run pytest
uv run python -m pipeline.build_risk_engine
docker build -t interjato-churn-mvp:test .
docker run -d --name interjato-churn-mvp-test \
  --memory=1g --cpus=1 -p 127.0.0.1:3100:3000 interjato-churn-mvp:test
uv run python tests/load_test.py \
  --base-url http://127.0.0.1:3100 \
  --container interjato-churn-mvp-test \
  --memory-limit-mib 1024 --duration 30 --users 10 30 50
docker stop interjato-churn-mvp-test
docker rm interjato-churn-mvp-test
```

O container temporário usado nesta execução foi encerrado e removido após a coleta.

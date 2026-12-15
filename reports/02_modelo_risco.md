# Modelo de Risco de Churn — Treino, Validação e Scoring

_Gerado em 2026-12-15 12:39 por `pipeline/build_risk_engine.py`._  
**Data de corte:** `2026-08-31T23:59:59-03:00` · **Horizonte:** 90 dias · **Saída:** `app/data/risk_snapshot.json`

## 1. Desenho anti-vazamento

- Snapshots mensais `t` de 2024-12-01 a 2026-06-01 (19 cortes). Features usam apenas eventos `< t`; estado de títulos, chamados e incidentes reconstruído em `t`.
- Rótulo = pedido de cancelamento com `Criado em` ∈ [t, t+90d): toda feature de um positivo é anterior ao pedido.
- Pontos/clientes que já tinham pedido antes de `t` saem da base daquele snapshot.
- Holdout temporal com purga: treino em `t + 90d ≤ 2026-01-01`, teste em `t ≥ 2026-01-01`.
- Campos de snapshot sem histórico (`status_titulo`, consumo de SLA por setor, `acknowledged`) ficam fora do modelo.

## 2. Bases de treino

| Nível | Exemplos (cliente×mês) | Positivos | Taxa base 90d | Features |
|---|---|---|---|---|
| Cliente | 17113 | 348 | 2.03% | 71 |
| Ponto | 73373 | 890 | 1.21% | 69 |

<details><summary>Positivos por snapshot (cliente)</summary>

| Snapshot | Clientes elegíveis | Com pedido em 90d |
|---|---|---|
| 2024-12-01 | 814 | 19 |
| 2025-01-01 | 838 | 19 |
| 2025-02-01 | 853 | 20 |
| 2025-03-01 | 877 | 15 |
| 2025-04-01 | 886 | 14 |
| 2025-05-01 | 900 | 17 |
| 2025-06-01 | 906 | 17 |
| 2025-07-01 | 908 | 16 |
| 2025-08-01 | 907 | 18 |
| 2025-09-01 | 907 | 18 |
| 2025-10-01 | 913 | 23 |
| 2025-11-01 | 916 | 22 |
| 2025-12-01 | 917 | 27 |
| 2026-01-01 | 920 | 23 |
| 2026-02-01 | 925 | 18 |
| 2026-03-01 | 932 | 15 |
| 2026-04-01 | 934 | 12 |
| 2026-05-01 | 931 | 18 |
| 2026-06-01 | 929 | 17 |

</details>

## 3. Validação temporal (holdout)

### Cliente — escolhido: `logistic_regression`

Treino: 9709 exemplos (196 positivos) · Teste: 5571 (103 positivos)

| Modelo | ROC AUC | Avg. Precision | Brier | Precisão top 10% | Recall top 10% | Lift top 10% |
|---|---|---|---|---|---|---|
| logistic_regression | 0.6704 | 0.0868 | 0.01815 | 0.0628 | 0.3398 | 3.4 |
| hist_gradient_boosting | 0.692 | 0.0851 | 0.0176 | 0.0682 | 0.3689 | 3.69 |

Queda de Average Precision ao neutralizar cada fonte: tecnico: -0.0184, financeiro: +0.0474, relacionamento: -0.0375, contexto: +0.0221

### Ponto — escolhido: `hist_gradient_boosting`

Treino: 40516 exemplos (548 positivos) · Teste: 24899 (216 positivos)

| Modelo | ROC AUC | Avg. Precision | Brier | Precisão top 10% | Recall top 10% | Lift top 10% |
|---|---|---|---|---|---|---|
| logistic_regression | 0.7723 | 0.1086 | 0.00939 | 0.045 | 0.5185 | 5.18 |
| hist_gradient_boosting | 0.7858 | 0.1974 | 0.0077 | 0.0414 | 0.4769 | 4.77 |

Queda de Average Precision ao neutralizar cada fonte: tecnico: -0.0639, financeiro: +0.1738, relacionamento: -0.0518, contexto: -0.0678

### Score agregado do cliente (max(modelo cliente, pior ponto))

| n | positivos | taxa_base | roc_auc | average_precision | brier | precisao_top10pct | recall_top10pct | lift_top10pct |
|---|---|---|---|---|---|---|---|---|
| 5571 | 103 | 0.0185 | 0.6789 | 0.1091 | 0.01781 | 0.0646 | 0.3495 | 3.5 |

Calibração das faixas no holdout:

| Faixa | Clientes×mês (teste) | Com pedido em 90d | Taxa observada |
|---|---|---|---|
| VERMELHO CRÍTICO | 77 | 19 | 24.7% |
| VERMELHO | 208 | 12 | 5.8% |
| AMARELO | 606 | 16 | 2.6% |
| VERDE | 4680 | 56 | 1.2% |

## 4. Scoring no corte (clientes ativos)

Clientes ativos pontuados: **920** · pontos ativos: **4234** · incidentes abertos no corte: 5 · receita mensal esperada em risco (Σ valor×prob): R$ 371.076,40

| Perfil | VERMELHO CRÍTICO | VERMELHO | AMARELO | VERDE | Total |
|---|---|---|---|---|---|
| Técnico | 0 | 0 | 6 | 461 | 467 |
| Financeiro | 5 | 3 | 5 | 129 | 142 |
| Relacionamento | 0 | 1 | 21 | 174 | 196 |
| Misto | 19 | 29 | 67 | 0 | 115 |

### Top 20 clientes

| ID | Cliente | Seg. | Score | Faixa | Prob. 90d | Perfil | Fontes relevantes | Origem |
|---|---|---|---|---|---|---|---|---|
| 1074 | Colégio Mar Verde | B2B | 93.6 | VERMELHO CRÍTICO | 89.9% | Misto | Técnico, Financeiro, Relacionamento | cliente |
| 4381 | Indústria Campo Forte | B2B | 93 | VERMELHO CRÍTICO | 81.0% | Financeiro | Financeiro | ponto |
| 6366 | Secretaria de Saúde Ventos Leve | B2G | 92.5 | VERMELHO CRÍTICO | 75.2% | Misto | Financeiro | ponto |
| 2090 | Instituto de Previdência Aurora Larga | B2G | 91.9 | VERMELHO CRÍTICO | 69.0% | Financeiro | Financeiro | ponto |
| 4706 | Secretaria de Educação Lagoa Firme | B2G | 90.8 | VERMELHO CRÍTICO | 60.3% | Misto | Técnico, Financeiro, Relacionamento | cliente |
| 7017 | Parque Eólico Vale Verde | B2B | 90.8 | VERMELHO CRÍTICO | 59.9% | Misto | Financeiro, Relacionamento | cliente |
| 1282 | Parque Eólico Ventos Azul | B2B | 88.9 | VERMELHO CRÍTICO | 49.0% | Misto | Técnico, Relacionamento | cliente |
| 7552 | Delegacia Regional Aurora Dourada | B2G | 88.3 | VERMELHO CRÍTICO | 46.1% | Misto | Técnico, Financeiro, Relacionamento | cliente |
| 2011 | Consórcio Intermunicipal Estrela Branca | B2G | 87.8 | VERMELHO CRÍTICO | 43.8% | Misto | Técnico, Relacionamento | ponto |
| 7212 | Hospital Estrela Verde | B2B | 85.7 | VERMELHO CRÍTICO | 36.4% | Financeiro | Financeiro | cliente |
| 6489 | Subestação Ventos Clara | B2B | 84.9 | VERMELHO CRÍTICO | 34.4% | Financeiro | Financeiro | cliente |
| 6701 | Logística Aurora Dourada | B2B | 84.3 | VERMELHO CRÍTICO | 32.8% | Misto | Técnico, Relacionamento | cliente |
| 7924 | Fórum Regional Serra Forte | B2G | 84.2 | VERMELHO CRÍTICO | 32.4% | Misto | Técnico, Relacionamento | cliente |
| 2967 | Logística Aurora Mansa | B2B | 81.6 | VERMELHO CRÍTICO | 27.0% | Misto | Técnico, Relacionamento | ponto |
| 5918 | Rede de Supermercados Pedra Leve | B2B | 81 | VERMELHO CRÍTICO | 26.1% | Misto | Relacionamento | cliente |
| 5603 | Indústria Serra Leve | B2B | 80.5 | VERMELHO CRÍTICO | 25.1% | Misto | Financeiro, Relacionamento | cliente |
| 6175 | Colégio Lagoa Forte | B2B | 79.8 | VERMELHO CRÍTICO | 24.1% | Misto | Técnico, Relacionamento | ponto |
| 6898 | Rede de Supermercados Vale Forte | B2B | 79.2 | VERMELHO CRÍTICO | 23.3% | Misto | Técnico, Relacionamento | ponto |
| 7361 | Logística Campo Verde | B2B | 78.9 | VERMELHO CRÍTICO | 22.8% | Misto | Técnico | ponto |
| 4690 | Rede de Supermercados Céu Leve | B2B | 78.3 | VERMELHO CRÍTICO | 22.0% | Misto | Técnico, Relacionamento | cliente |

## 5. Regras de perfil

- Contribuição de cada fonte = `logit(p) − logit(p com a fonte neutralizada na mediana da base)`; relevante se ≥ ln(1,5) ≈ 0.405 **e** houver sinal observado.
- **Misto**: ≥ 2 fontes relevantes, ou 1 fonte relevante + agravante (vigência ≤ 90 dias ou pedido anterior) com contribuição de contexto relevante.
- Só há fonte relevante em clientes com faixa ≥ AMARELO; clientes VERDE recebem a fonte dominante (intensidade baixa).
- **Técnico / Financeiro / Relacionamento**: a única fonte relevante; sem fonte relevante, a de maior contribuição com sinal observado.
- Financeiro compara atraso com o próprio histórico do cliente e com a mediana do segmento (B2G paga estruturalmente mais tarde que B2B).

## 6. Mobilização multi-setor e radar proativo

- Todo cliente AMARELO/VERMELHO/VERMELHO CRÍTICO gera alerta para **NOC, Comercial, Projetos e Financeiro** com SLA de triagem de 24 h.
- Setor líder: Técnico agudo (incidente ativo ou radar) → NOC; Técnico crônico → Projetos; Financeiro → Financeiro; Relacionamento e Misto → Comercial (ponto focal de retenção).
- Setor líder (clientes em risco): NOC 10, Comercial 80, Projetos 30, Financeiro 36.
- Radar de atendimento proativo: ponto com ≥3 alarmes Zabbix (ou incidente ativo) e ≥1 chamado nos últimos 14 dias. Clientes marcados: **35** (27 sem atraso no Omie). Clientes VERDE marcados recebem alerta preventivo para NOC + Comercial.

## 7. Limitações

- Poucos positivos (≈ 130 pedidos em 24 meses); ~35% dos pedidos são por encerramento da unidade, pouco previsível pelos sinais operacionais.
- A probabilidade de cliente usa `max` como limite inferior de P(algum pedido); contagens correlacionadas entre pontos não são somadas.
- Consumo de SLA por setor é snapshot sem histórico: usado só como evidência.

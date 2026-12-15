/**
 * Orçamento de latência por interação (< 280 ms do clique ao último quadro).
 * Filtros e navegação marcam o instante do clique; animações que dependem da resposta
 * do servidor (contagem dos KPIs) encurtam a duração para terminar dentro do orçamento.
 */
const ORCAMENTO_S = 0.25;
const MINIMO_S = 0.1;
let tInteracao = Number.NEGATIVE_INFINITY;

export function marcarInteracao() {
  tInteracao = performance.now();
}

/** Duração (s) que ainda cabe no orçamento da última interação; sem interação recente, `max`. */
export function duracaoNoOrcamento(max: number, minimo = MINIMO_S): number {
  if (typeof performance === "undefined") return max; // SSR
  const decorrido = (performance.now() - tInteracao) / 1000;
  if (decorrido > 1) return max;
  return Math.min(max, Math.max(minimo, ORCAMENTO_S - decorrido));
}

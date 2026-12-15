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
// `alvo` menor que o orçamento desconta o atraso entre o commit e o 1º quadro da animação (~30 ms).
export function duracaoNoOrcamento(max: number, minimo = MINIMO_S, alvo = ORCAMENTO_S): number {
  if (typeof performance === "undefined") return max; // SSR
  const decorrido = (performance.now() - tInteracao) / 1000;
  if (decorrido > 1) return max;
  return Math.min(max, Math.max(minimo, alvo - decorrido));
}

/**
 * A entrada ainda cabe no orçamento? Falso quando a resposta chegou tarde demais
 * (restam < `minimo` s): o conteúdo aparece direto, sem esticar o total além de 280 ms.
 */
export function cabeNoOrcamento(minimo: number, alvo = ORCAMENTO_S): boolean {
  if (typeof performance === "undefined") return true;
  const decorrido = (performance.now() - tInteracao) / 1000;
  return decorrido > 1 || alvo - decorrido >= minimo;
}

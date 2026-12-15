/**
 * Orçamento de movimento: toda transição/interação termina em < 280 ms.
 * Só animamos `opacity` e `transform` (compostos na GPU, sem reflow).
 */
export const EASE_RAPIDO = [0.2, 0, 0, 1] as const; // ease-out "snappy"

/** Transição padrão (abas, filtros, navegação). */
export const TRANSICAO = { duration: 0.2, ease: "easeOut" } as const;

/** Entrada de blocos do Raio-X. */
export const ENTRADA = { duration: 0.22, ease: EASE_RAPIDO } as const;

/** Contagem dos números animados. */
export const DURACAO_NUMERO = 0.25; // máximo; encurta para caber no orçamento da interação (orcamento.ts)

/** Máximo de itens de lista animados individualmente (o resto aparece com o bloco). */
export const MAX_ITENS_ANIMADOS = 15;

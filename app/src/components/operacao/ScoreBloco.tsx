import { FAIXA_COR, FAIXA_ROTULO } from "@/lib/format";
import type { Faixa } from "@/lib/types";

/** Bloco de score da lista (adaptado do `central_cx`): número + faixa escrita, cor de status da paleta. */
export function ScoreBloco({ score, faixa }: { score: number; faixa: Faixa }) {
  const cor = FAIXA_COR[faixa];
  return (
    <span
      className="flex h-[52px] flex-col items-center justify-center rounded-md leading-none"
      style={{ background: `color-mix(in oklab, ${cor} 16%, transparent)`, boxShadow: `inset 0 0 0 1px color-mix(in oklab, ${cor} 45%, transparent), inset 3px 0 0 ${cor}` }}
      aria-label={`Score ${score}, faixa ${FAIXA_ROTULO[faixa]}`}
    >
      <span className="tabular text-xl font-semibold">{score}</span>
      <span className="mt-1 text-[10px] text-ink-2">{FAIXA_ROTULO[faixa].replace("Vermelho ", "")}</span>
    </span>
  );
}

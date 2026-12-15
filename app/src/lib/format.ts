import type { Faixa, Perfil, VigenciaStatus } from "./types";

const brlFmt = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const brlCompact = new Intl.NumberFormat("pt-BR", {
  style: "currency",
  currency: "BRL",
  notation: "compact",
  maximumFractionDigits: 1,
});
const numFmt = new Intl.NumberFormat("pt-BR");
const TZ = "America/Fortaleza";
const dataFmt = new Intl.DateTimeFormat("pt-BR", { timeZone: TZ });
const dataHoraFmt = new Intl.DateTimeFormat("pt-BR", {
  timeZone: TZ,
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
  hour: "2-digit",
  minute: "2-digit",
});

export const brl = (v: number) => brlFmt.format(v);
export const brlK = (v: number) => brlCompact.format(v);
// Formatadores Intl criados uma vez (criar um por chamada custa caro em listas e animações).
const numFmts = new Map<number, Intl.NumberFormat>();
export const num = (v: number, casas = 0) => {
  let f = numFmts.get(casas);
  if (!f) numFmts.set(casas, (f = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: casas, maximumFractionDigits: casas })));
  return f.format(v);
};
export const int = (v: number) => numFmt.format(Math.round(v));
export const pct = (v: number, casas = 1) => `${num(100 * v, casas)}%`;

export function data(iso: string | null | undefined): string {
  if (!iso) return "—";
  // Datas "YYYY-MM-DD" sem hora: não converter fuso.
  if (/^\d{4}-\d{2}-\d{2}$/.test(iso)) {
    const [y, m, d] = iso.split("-");
    return `${d}/${m}/${y}`;
  }
  return dataFmt.format(new Date(iso));
}

export function dataHora(iso: string | null | undefined): string {
  if (!iso) return "—";
  return dataHoraFmt.format(new Date(iso));
}

export function duracao(min: number): string {
  if (min < 60) return `${Math.round(min)} min`;
  if (min < 60 * 48) return `${num(min / 60, 1)} h`;
  return `${num(min / 1440, 1)} d`;
}

/** Cores de STATUS (reservadas) para as faixas; sempre acompanhadas de ícone + rótulo. */
export const FAIXA_COR: Record<Faixa, string> = {
  "VERMELHO CRÍTICO": "var(--st-critical)",
  VERMELHO: "var(--st-serious)",
  AMARELO: "var(--st-warning)",
  VERDE: "var(--st-good)",
};

export const FAIXA_ROTULO: Record<Faixa, string> = {
  "VERMELHO CRÍTICO": "Vermelho Crítico",
  VERMELHO: "Vermelho",
  AMARELO: "Amarelo",
  VERDE: "Verde",
};

/** Cores CATEGÓRICAS (identidade) para os perfis — ordem fixa validada (azul, laranja, água, violeta). */
export const PERFIL_COR: Record<Perfil, string> = {
  Técnico: "var(--cat-1)",
  Financeiro: "var(--cat-2)",
  Relacionamento: "var(--cat-3)",
  Misto: "var(--cat-4)",
};

/** Fonte de dado ↔ mesma cor do perfil que ela alimenta. */
export const FONTE_COR: Record<string, string> = {
  Zabbix: "var(--cat-1)",
  Omie: "var(--cat-2)",
  Bitrix24: "var(--cat-3)",
};

export const GRUPO_ROTULO: Record<string, string> = {
  tecnico: "Técnico",
  financeiro: "Financeiro",
  relacionamento: "Relacionamento",
  contexto: "Contrato / histórico",
};

export const GRUPO_COR: Record<string, string> = {
  tecnico: "var(--cat-1)",
  financeiro: "var(--cat-2)",
  relacionamento: "var(--cat-3)",
  contexto: "var(--ink-2)",
};

export function vigenciaTexto(status: VigenciaStatus, dias: number | null): string {
  if (status === "sem_dado" || dias === null) return "sem dado";
  if (status === "vencida_em_prorrogacao") return `vencida há ${-dias}d · prorrogação`;
  if (status === "a_vencer_90d") return `vence em ${dias}d`;
  return `vigente (${dias}d)`;
}

export const DONO_COR: Record<string, string> = {
  NOC: "var(--cat-1)",
  Financeiro: "var(--cat-2)",
  Comercial: "var(--cat-3)",
  Projetos: "var(--cat-4)",
};

/** Score exibido truncado (74,9 → 74) para nunca contradizer o limiar da faixa. */
export const scoreTxt = (s: number) => String(Math.floor(s));

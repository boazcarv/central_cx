import "server-only";

import { readFileSync, statSync } from "node:fs";
import path from "node:path";

import {
  FAIXAS,
  PERFIS,
  type Cliente,
  type EventoTimeline,
  type Faixa,
  type LinhaFila,
  type Perfil,
  type Snapshot,
  type Timeline,
} from "./types";

/**
 * Camada de dados exclusivamente de servidor: os JSONs gerados por
 * `pipeline/build_risk_engine.py` (~9 MB + ~5 MB) são lidos do disco uma vez
 * e recarregados quando o arquivo muda. Somente recortes chegam ao navegador.
 */
const DATA_DIR = path.join(process.cwd(), "data");

type Cache<T> = { mtime: number; value: T };
const g = globalThis as unknown as { __snap?: Cache<Snapshot>; __tl?: Cache<Timeline>; __idx?: Map<number, Cliente> };

function load<T>(file: string, key: "__snap" | "__tl"): T {
  const full = path.join(DATA_DIR, file);
  const mtime = statSync(full).mtimeMs;
  const cached = g[key] as Cache<T> | undefined;
  if (cached && cached.mtime === mtime) return cached.value;
  const value = JSON.parse(readFileSync(full, "utf-8")) as T;
  (g as Record<string, unknown>)[key] = { mtime, value };
  if (key === "__snap") g.__idx = undefined;
  return value;
}

export function getSnapshot(): Snapshot {
  return load<Snapshot>("risk_snapshot.json", "__snap");
}

export function getCliente(id: number): Cliente | undefined {
  const snap = getSnapshot();
  if (!g.__idx) g.__idx = new Map(snap.clientes.map((c) => [c.id, c]));
  return g.__idx.get(id);
}

export function getTimeline(id: number): { meta: Timeline["meta"]; eventos: EventoTimeline[] } {
  const tl = load<Timeline>("risk_timeline.json", "__tl");
  return { meta: tl.meta, eventos: tl.clientes[String(id)] ?? [] };
}

// ------------------------------------------------------------------ filtros

/** "Interjato Serviços - IS" é a operação EVOS (títulos dos chamados "[EVOS]"). */
export const EMPRESAS = { EVOS: "Interjato Serviços - IS", Mesotech: "Mesotech" } as const;
export type EmpresaKey = keyof typeof EMPRESAS;

export function empresaCurta(nome: string): string {
  return nome === EMPRESAS.EVOS ? "EVOS" : nome;
}

export interface Filtros {
  empresa?: EmpresaKey;
  segmento?: "B2B" | "B2G";
  perfil?: Perfil;
  faixa?: Faixa;
  q?: string;
}

type SP = Record<string, string | string[] | undefined>;
const one = (v: string | string[] | undefined) => (Array.isArray(v) ? v[0] : v);

export function parseFiltros(sp: SP): Filtros {
  const f: Filtros = {};
  const empresa = one(sp.empresa);
  if (empresa && empresa in EMPRESAS) f.empresa = empresa as EmpresaKey;
  const seg = one(sp.segmento);
  if (seg === "B2B" || seg === "B2G") f.segmento = seg;
  const perfil = one(sp.perfil);
  if (perfil && (PERFIS as string[]).includes(perfil)) f.perfil = perfil as Perfil;
  const faixa = one(sp.faixa);
  if (faixa && (FAIXAS as string[]).includes(faixa)) f.faixa = faixa as Faixa;
  const q = one(sp.q)?.trim();
  if (q) f.q = q;
  return f;
}

function normaliza(s: string) {
  return s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();
}

export function filtrarClientes(f: Filtros): Cliente[] {
  const q = f.q ? normaliza(f.q) : null;
  const qDigits = f.q?.replace(/\D/g, "");
  return getSnapshot().clientes.filter(
    (c) =>
      (!f.empresa || c.empresa_contrato === EMPRESAS[f.empresa]) &&
      (!f.segmento || c.segmento === f.segmento) &&
      (!f.perfil || c.perfil === f.perfil) &&
      (!f.faixa || c.faixa === f.faixa) &&
      (!q ||
        normaliza(c.nome).includes(q) ||
        String(c.id) === f.q ||
        (!!qDigits && qDigits.length >= 4 && c.cnpj.replace(/\D/g, "").includes(qDigits))),
  );
}

// ------------------------------------------------------------------ agregações

export const EM_RISCO: Faixa[] = ["VERMELHO CRÍTICO", "VERMELHO"];

export function resumir(clientes: Cliente[]) {
  const porFaixa = Object.fromEntries(FAIXAS.map((f) => [f, { clientes: 0, mrr: 0 }])) as Record<
    Faixa,
    { clientes: number; mrr: number }
  >;
  const perfilXFaixa = Object.fromEntries(
    PERFIS.map((p) => [p, Object.fromEntries(FAIXAS.map((f) => [f, 0]))]),
  ) as Record<Perfil, Record<Faixa, number>>;
  let mrr = 0;
  let mrrEsperado = 0;
  let pontos = 0;
  let incidentesAbertos = 0;
  let titulosAtrasados = 0;
  let valorAtrasado = 0;
  let cancelEmAndamento = 0;
  for (const c of clientes) {
    porFaixa[c.faixa].clientes += 1;
    porFaixa[c.faixa].mrr += c.valor_mensal;
    perfilXFaixa[c.perfil][c.faixa] += 1;
    mrr += c.valor_mensal;
    mrrEsperado += c.valor_mensal * c.probabilidade_90d;
    pontos += c.n_pontos_ativos;
    incidentesAbertos += c.incidentes_abertos.length;
    titulosAtrasados += c.financeiro.titulos_atrasados;
    valorAtrasado += c.financeiro.valor_atrasado;
    if (c.cancelamento_em_andamento) cancelEmAndamento += 1;
  }
  const mrrEmRisco = EM_RISCO.reduce((s, f) => s + porFaixa[f].mrr, 0);
  const clientesEmRisco = EM_RISCO.reduce((s, f) => s + porFaixa[f].clientes, 0);
  return {
    clientes: clientes.length,
    pontos,
    mrr,
    mrrEmRisco,
    clientesEmRisco,
    mrrEsperado,
    incidentesAbertos,
    titulosAtrasados,
    valorAtrasado,
    cancelEmAndamento,
    porFaixa,
    perfilXFaixa,
  };
}

export type Resumo = ReturnType<typeof resumir>;

/** Próxima ação = menor prazo; em empate, a ação específica vence o "plano de recuperação" genérico. */
export function proximaAcao(c: Cliente) {
  const generica = (t: string) => t.startsWith("Abrir plano de recuperação");
  return [...c.acoes].sort((a, b) => a.prazo_dias - b.prazo_dias || Number(generica(a.acao)) - Number(generica(b.acao)))[0] ?? null;
}

export function linhaFila(c: Cliente): LinhaFila {
  return {
    id: c.id,
    nome: c.nome,
    segmento: c.segmento,
    empresa: empresaCurta(c.empresa_contrato),
    score: c.score,
    faixa: c.faixa,
    perfil: c.perfil,
    motivo: c.motivo_resumido,
    valor_mensal: c.valor_mensal,
    vigencia_fim: c.vigencia_fim,
    dias_para_vigencia_fim: c.dias_para_vigencia_fim,
    vigencia_status: c.vigencia_status,
    proxima_acao: proximaAcao(c),
    n_acoes: c.acoes.length,
    cancelamento_em_andamento: c.cancelamento_em_andamento,
  };
}

export type Ordem = "score" | "valor" | "prazo" | "vigencia";

export function ordenar(clientes: Cliente[], ordem: Ordem, dir: "asc" | "desc"): Cliente[] {
  const k = (c: Cliente): number => {
    switch (ordem) {
      case "valor":
        return c.valor_mensal;
      case "prazo":
        return c.acoes[0]?.prazo_dias ?? 999;
      case "vigencia":
        return c.dias_para_vigencia_fim ?? 9999;
      default:
        return c.score;
    }
  };
  const s = dir === "asc" ? 1 : -1;
  // desempate estável: score desc
  return [...clientes].sort((a, b) => s * (k(a) - k(b)) || b.score - a.score);
}

export function parseOrdem(sp: SP): { ordem: Ordem; dir: "asc" | "desc"; pagina: number } {
  const o = one(sp.ordem);
  const ordem: Ordem = o === "valor" || o === "prazo" || o === "vigencia" ? o : "score";
  const d = one(sp.dir);
  const padraoAsc = ordem === "prazo" || ordem === "vigencia";
  const dir = d === "asc" || d === "desc" ? d : padraoAsc ? "asc" : "desc";
  const pagina = Math.max(1, Number.parseInt(one(sp.pagina) ?? "1", 10) || 1);
  return { ordem, dir, pagina };
}

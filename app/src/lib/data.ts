import "server-only";

import { readFileSync, statSync } from "node:fs";
import path from "node:path";

import {
  FAIXAS,
  PERFIS,
  SETORES,
  type Cliente,
  type EventoTimeline,
  type Faixa,
  type LinhaFila,
  type Perfil,
  type Setor,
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
  lider?: Setor;
  proativo?: "1";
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
  const lider = one(sp.lider);
  if (lider && (SETORES as string[]).includes(lider)) f.lider = lider as Setor;
  if (one(sp.proativo) === "1") f.proativo = "1";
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
      (!f.lider || c.mobilizacao?.setor_lider === f.lider) &&
      (!f.proativo || c.atendimento_proativo) &&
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
  const generica = (t: string) => t.startsWith("Conduzir o plano de recuperação");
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
    setor_lider: c.mobilizacao?.setor_lider ?? null,
    prazo_triagem: c.mobilizacao?.prazo_triagem ?? null,
    atendimento_proativo: c.atendimento_proativo,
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

// ------------------------------------------------------------------ piloto, mobilização e mapa de dores

/** Faixas que disparam alerta multi-setor (NOC, Comercial, Projetos e Financeiro) com triagem em 24h. */
export const EM_ALERTA: Faixa[] = ["VERMELHO CRÍTICO", "VERMELHO", "AMARELO"];

export interface BasePiloto {
  faixa: Faixa;
  clientes: number;
  cancelEsperados: number; // Σ probabilidade 90d
  mrr: number;
  mrrEsperado: number; // Σ valor × probabilidade
}

export function basePiloto(clientes: Cliente[]): BasePiloto[] {
  return EM_ALERTA.map((faixa) => {
    const cs = clientes.filter((c) => c.faixa === faixa);
    return {
      faixa,
      clientes: cs.length,
      cancelEsperados: cs.reduce((s, c) => s + c.probabilidade_90d, 0),
      mrr: cs.reduce((s, c) => s + c.valor_mensal, 0),
      mrrEsperado: cs.reduce((s, c) => s + c.valor_mensal * c.probabilidade_90d, 0),
    };
  });
}

export function resumoMobilizacao(clientes: Cliente[]) {
  const porLider = Object.fromEntries(SETORES.map((s) => [s, { clientes: 0, mrr: 0 }])) as Record<Setor, { clientes: number; mrr: number }>;
  let risco = 0;
  let preventivo = 0;
  let prazo: string | null = null;
  for (const c of clientes) {
    const m = c.mobilizacao;
    if (!m) continue;
    prazo = m.prazo_triagem;
    if (m.tipo === "preventivo") {
      preventivo += 1;
      continue;
    }
    risco += 1;
    porLider[m.setor_lider].clientes += 1;
    porLider[m.setor_lider].mrr += c.valor_mensal;
  }
  return { risco, preventivo, porLider, prazo };
}

export interface DorChamado {
  problema: string;
  causa: string;
  chamados: number;
  clientes: number;
  repetidos: number;
  slaViolado: number;
  visitaSemResolucao: number;
  mrr: number;
}

export interface DorZabbix {
  alarme: string;
  incidentes: number;
  clientes: number;
  pontos: number;
  indispMin: number;
  sev5: number;
}

/** Agrupa os problemas de suporte (Problema × Causa raiz) e os alarmes Zabbix dos últimos 90 dias. */
export function mapaDores(clientes: Cliente[]) {
  const ch = new Map<string, DorChamado & { _cli: Set<number> }>();
  const zb = new Map<string, DorZabbix & { _cli: Set<number> }>();
  for (const c of clientes) {
    const d = c.dores_90d;
    if (!d) continue;
    for (const x of d.chamados) {
      const k = `${x.problema}|${x.causa}`;
      const o =
        ch.get(k) ??
        { problema: x.problema, causa: x.causa, chamados: 0, clientes: 0, repetidos: 0, slaViolado: 0, visitaSemResolucao: 0, mrr: 0, _cli: new Set<number>() };
      o.chamados += x.n;
      o.repetidos += x.repetidos;
      o.slaViolado += x.sla_violado;
      o.visitaSemResolucao += x.visita_sem_resolucao;
      if (!o._cli.has(c.id)) {
        o._cli.add(c.id);
        o.mrr += c.valor_mensal;
      }
      ch.set(k, o);
    }
    for (const x of d.zabbix) {
      const o = zb.get(x.alarme) ?? { alarme: x.alarme, incidentes: 0, clientes: 0, pontos: 0, indispMin: 0, sev5: 0, _cli: new Set<number>() };
      o.incidentes += x.n;
      o.pontos += x.pontos;
      o.indispMin += x.indisp_min;
      o.sev5 += x.sev5;
      o._cli.add(c.id);
      zb.set(x.alarme, o);
    }
  }
  const limpa = <T extends { _cli: Set<number>; clientes: number }>(o: T) => {
    const { _cli, ...rest } = o;
    return { ...rest, clientes: _cli.size } as Omit<T, "_cli">;
  };
  const chamados = [...ch.values()].map(limpa).sort((a, b) => b.chamados - a.chamados);
  const zabbix = [...zb.values()].map(limpa).sort((a, b) => b.incidentes - a.incidentes);
  return { chamados, zabbix, clientes: clientes.filter((c) => c.dores_90d).length };
}

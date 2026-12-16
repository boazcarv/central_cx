import "server-only";

import { empresaCurta, getCliente, getSnapshot, getTimeline } from "@/lib/data";
import type { Acao, Cliente, Comunicacao, Faixa, Perfil, Setor } from "@/lib/types";

/**
 * Adaptador da visão operacional (telas vindas de `central_cx/`).
 *
 * Lê `app/data/risk_snapshot.json` (e a timeline) só no servidor e entrega aos componentes
 * um formato enxuto e acionável: score/faixa, motivo resumido, ponto afetado, setor líder,
 * SLA de triagem de 24 h e canais de contato. Não repassa probabilidades, contribuições dos
 * grupos (pesos), cenários nem métricas do modelo. O schema do pipeline não muda.
 */

// ------------------------------------------------------------------ tipos expostos

export type Categoria = "Técnico" | "Financeiro" | "Relacionamento" | "Contexto";
export type Canal = "WhatsApp" | "SMS" | "E-mail";

export interface CxLinha {
  id: number;
  nome: string;
  empresa: string;
  segmento: "B2B" | "B2G";
  score: number;
  faixa: Faixa;
  perfil: Perfil;
  motivo: string;
  ponto: string | null;
  setorLider: Setor | null;
  alerta: "risco" | "preventivo" | null;
  prazoTriagem: string | null;
  valorMensal: number;
  proximaAcao: Pick<Acao, "acao" | "dono" | "prazo"> | null;
  proativo: boolean;
  cancelamento: boolean;
  canais: Canal[];
  /** Texto normalizado (nome, ID, CNPJ) para a busca instantânea no navegador. */
  busca: string;
}

export interface CxResumo {
  total: number;
  porFaixa: Record<Faixa, number>;
  emAlerta: number;
  mrrEmAlerta: number;
  criticos: number;
  preventivos: number;
  proativos: number;
  cancelamentos: number;
  porPerfil: Record<Perfil, number>;
  porLider: Record<Setor, number>;
  prazoTriagem: string | null;
  dataCorte: string;
}

export interface CxEvento {
  t: string;
  fonte: "Zabbix" | "Bitrix24" | "Omie";
  texto: string;
  destaque: boolean;
}

export interface CxFicha {
  id: number;
  nome: string;
  empresa: string;
  segmento: "B2B" | "B2G";
  local: string;
  nPontos: number;
  valorMensal: number;
  vigencia: { fim: string | null; dias: number | null; status: Cliente["vigencia_status"] };
  score: number;
  faixa: Faixa;
  limites: { faixa: Faixa; min: number }[];
  perfil: Perfil;
  fontes: Perfil[];
  motivo: string;
  interpretacao: string;
  agravantes: string[];
  cancelamento: boolean;
  evidencias: { fonte: string; categoria: Categoria; texto: string }[];
  /** Quantas evidências por categoria (contagem de fatos, não peso do modelo). */
  categorias: { categoria: Categoria; n: number }[];
  acoes: Acao[];
  mobilizacao: {
    tipo: "risco" | "preventivo";
    setorLider: Setor;
    motivoLider: string;
    prazo: string;
    alertaEm: string;
    papeis: Partial<Record<Setor, string>>;
    notificados: Setor[];
  } | null;
  comunicacao: Comunicacao | null;
  pontoAfetado: string | null;
  incidentesAbertos: { ponto: string; nome: string; severidade: number; desde: string; duracaoMin: number }[];
  radar: { ponto: string; municipio: string; alarmes: number; abertos: number; chamados: number; alarme: string }[];
  pontos: { id: number; nome: string; municipio: string; faixa: Faixa; score: number; incidentesAbertos: number; chamadosAbertos: number; incidentes30d: number; slaMin: number }[];
  financeiro: { titulos: number; valor: number; maiorAtraso: number };
  semanas: { rotulos: string[]; series: { nome: string; fonte: "Zabbix" | "Bitrix24"; valores: number[] }[] };
  faturas: { vencimento: string; nf: string; valor: number; atraso: number; situacao: string; aberta: boolean }[];
  eventos: CxEvento[];
  vizinhos: { anterior: number | null; proximo: number | null; posicao: number; total: number };
}

// ------------------------------------------------------------------ utilidades

const CATEGORIA: Record<string, Categoria> = {
  tecnico: "Técnico",
  financeiro: "Financeiro",
  relacionamento: "Relacionamento",
  contexto: "Contexto",
};

const ORDEM_FAIXA: Record<Faixa, number> = { "VERMELHO CRÍTICO": 0, VERMELHO: 1, AMARELO: 2, VERDE: 3 };

const normaliza = (s: string) => s.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

/** Remove o prefixo "<cliente> - " do nome do ponto. */
function pontoCurto(cliente: string, ponto: string): string {
  const p = `${cliente} - `;
  return ponto.startsWith(p) ? ponto.slice(p.length) : ponto;
}

/** Tira da interpretação a probabilidade bruta e a comparação com a taxa base do modelo. */
export function semDetalheDeModelo(txt: string): string {
  return txt
    .replace(/\s*\((?:[^)]*probabilidade|[^)]*taxa base)[^)]*\)/gi, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function pontoAfetado(c: Cliente): string | null {
  const nome = c.comunicacao?.ponto_afetado ?? c.radar_proativo[0]?.ponto ?? c.incidentes_abertos[0]?.ponto;
  if (nome) return pontoCurto(c.nome, nome);
  const pior = c.pontos.filter((p) => p.faixa !== "VERDE").sort((a, b) => b.score - a.score)[0];
  return pior ? pontoCurto(c.nome, pior.nome) : null;
}

function proximaAcao(c: Cliente): CxLinha["proximaAcao"] {
  const a = [...c.acoes].sort((x, y) => x.prazo_dias - y.prazo_dias)[0];
  return a ? { acao: a.acao, dono: a.dono, prazo: a.prazo } : null;
}

function ordenarFila(a: Cliente, b: Cliente) {
  return ORDEM_FAIXA[a.faixa] - ORDEM_FAIXA[b.faixa] || b.score - a.score || b.valor_mensal - a.valor_mensal;
}

// ------------------------------------------------------------------ lista + resumo

type CacheLista = { snap: unknown; linhas: CxLinha[]; ordem: number[] };
const g = globalThis as unknown as { __cxLista?: CacheLista };

function linha(c: Cliente): CxLinha {
  return {
    id: c.id,
    nome: c.nome,
    empresa: empresaCurta(c.empresa_contrato),
    segmento: c.segmento,
    score: Math.floor(c.score),
    faixa: c.faixa,
    perfil: c.perfil,
    motivo: c.motivo_resumido,
    ponto: pontoAfetado(c),
    setorLider: c.mobilizacao?.setor_lider ?? null,
    alerta: c.mobilizacao?.tipo ?? null,
    prazoTriagem: c.mobilizacao?.prazo_triagem ?? null,
    valorMensal: c.valor_mensal,
    proximaAcao: proximaAcao(c),
    proativo: c.atendimento_proativo,
    cancelamento: c.cancelamento_em_andamento,
    canais: (c.comunicacao?.canais ?? []).map((k) => k.canal),
    busca: `${normaliza(c.nome)} ${c.id} ${c.cnpj.replace(/\D/g, "")}`,
  };
}

/** Lista operacional ordenada (faixa, score, valor). Recalculada só quando o snapshot muda. */
export function listaOperacional(): CxLinha[] {
  const snap = getSnapshot();
  if (g.__cxLista?.snap !== snap) {
    const ordenados = [...snap.clientes].sort(ordenarFila);
    g.__cxLista = { snap, linhas: ordenados.map(linha), ordem: ordenados.map((c) => c.id) };
  }
  return g.__cxLista.linhas;
}

export function resumoOperacional(linhas: CxLinha[] = listaOperacional()): CxResumo {
  const snap = getSnapshot();
  const porFaixa = { "VERMELHO CRÍTICO": 0, VERMELHO: 0, AMARELO: 0, VERDE: 0 } as Record<Faixa, number>;
  const porPerfil = { Técnico: 0, Financeiro: 0, Relacionamento: 0, Misto: 0 } as Record<Perfil, number>;
  const porLider = { NOC: 0, Comercial: 0, Projetos: 0, Financeiro: 0 } as Record<Setor, number>;
  let emAlerta = 0, mrr = 0, preventivos = 0, proativos = 0, cancelamentos = 0;
  let prazo: string | null = null;
  for (const l of linhas) {
    porFaixa[l.faixa] += 1;
    if (l.proativo) proativos += 1;
    if (l.cancelamento) cancelamentos += 1;
    if (l.alerta === "preventivo") preventivos += 1;
    if (l.faixa !== "VERDE") {
      emAlerta += 1;
      mrr += l.valorMensal;
      porPerfil[l.perfil] += 1;
    }
    if (l.setorLider) porLider[l.setorLider] += 1;
    if (l.prazoTriagem && (!prazo || l.prazoTriagem < prazo)) prazo = l.prazoTriagem;
  }
  return {
    total: linhas.length,
    porFaixa,
    emAlerta,
    mrrEmAlerta: mrr,
    criticos: porFaixa["VERMELHO CRÍTICO"],
    preventivos,
    proativos,
    cancelamentos,
    porPerfil,
    porLider,
    prazoTriagem: prazo,
    dataCorte: snap.meta.data_corte,
  };
}

// ------------------------------------------------------------------ ficha

const SEMANAS = 13;
const DIA_MS = 86_400_000;
const dm = (d: Date) => d.toLocaleDateString("pt-BR", { day: "2-digit", month: "2-digit", timeZone: "America/Fortaleza" });

function textoEvento(e: ReturnType<typeof getTimeline>["eventos"][number]): CxEvento | null {
  const onde = e.ponto ? ` · ${e.ponto}` : "";
  switch (e.tipo) {
    case "incidente":
      return { t: e.t, fonte: "Zabbix", texto: `${e.titulo}${onde}${e.aberto ? " · ativo no corte" : ""}`, destaque: !!e.aberto || (e.sev ?? 0) >= 5 };
    case "chamado": {
      const marcas = [e.repetido && "reincidente", e.sla_violado && "SLA violado", e.visita_sem_resolucao && "visita sem resolução", e.aberto && "aberto"].filter(Boolean);
      return { t: e.t, fonte: "Bitrix24", texto: `${e.titulo}${onde}${marcas.length ? ` · ${marcas.join(", ")}` : ""}`, destaque: !!(e.sla_violado || e.repetido) };
    }
    case "sla_estourado":
      return { t: e.t, fonte: "Bitrix24", texto: `${e.titulo}${onde}`, destaque: true };
    case "cancelamento":
      return { t: e.t, fonte: "Bitrix24", texto: `${e.titulo}${e.etapa ? ` · ${e.etapa}` : ""}`, destaque: true };
    case "pagamento_atrasado":
      return { t: e.t, fonte: "Omie", texto: e.titulo, destaque: (e.dias_atraso ?? 0) > 5 };
    case "vencimento":
      return e.status === "atrasado" ? { t: e.t, fonte: "Omie", texto: `${e.titulo} · em atraso há ${e.dias_atraso} dia(s)`, destaque: true } : null;
    default:
      return null;
  }
}

const SITUACAO: Record<string, string> = {
  pago_em_dia: "Paga em dia",
  pago_com_atraso: "Paga com atraso",
  atrasado: "Em atraso",
  a_vencer: "A vencer",
};

export function fichaOperacional(id: number): CxFicha | null {
  const c = getCliente(id);
  if (!c) return null;
  const snap = getSnapshot();
  const { eventos } = getTimeline(id);

  // Sinais por semana: 13 semanas encerrando no corte.
  const fim = new Date(snap.meta.data_corte).getTime();
  const series = [
    { nome: "Alarmes Zabbix", fonte: "Zabbix" as const, tipo: "incidente", valores: Array(SEMANAS).fill(0) as number[] },
    { nome: "Chamados", fonte: "Bitrix24" as const, tipo: "chamado", valores: Array(SEMANAS).fill(0) as number[] },
    { nome: "SLA estourado", fonte: "Bitrix24" as const, tipo: "sla_estourado", valores: Array(SEMANAS).fill(0) as number[] },
  ];
  for (const e of eventos) {
    const s = series.find((x) => x.tipo === e.tipo);
    if (!s) continue;
    const k = Math.floor((fim - new Date(e.t).getTime()) / (7 * DIA_MS));
    if (k >= 0 && k < SEMANAS) s.valores[SEMANAS - 1 - k] += 1;
  }
  const rotulos = Array.from({ length: SEMANAS }, (_, i) => dm(new Date(fim - (SEMANAS - 1 - i) * 7 * DIA_MS - 6 * DIA_MS)));

  const faturas = eventos
    .filter((e) => e.tipo === "vencimento")
    .sort((a, b) => b.t.localeCompare(a.t))
    .slice(0, 6)
    .map((e) => ({
      vencimento: e.t,
      nf: e.titulo.split(" — ")[0],
      valor: e.valor ?? 0,
      atraso: e.dias_atraso ?? 0,
      situacao: SITUACAO[e.status ?? ""] ?? "—",
      aberta: e.status === "atrasado",
    }));

  const ultimos = [...eventos]
    .sort((a, b) => b.t.localeCompare(a.t))
    .map(textoEvento)
    .filter((e): e is CxEvento => !!e)
    .slice(0, 12);

  const evidencias = c.evidencias.map((e) => ({ fonte: e.fonte, categoria: CATEGORIA[e.grupo] ?? "Contexto", texto: e.texto }));
  const categorias = (["Técnico", "Financeiro", "Relacionamento", "Contexto"] as Categoria[]).map((categoria) => ({
    categoria,
    n: evidencias.filter((e) => e.categoria === categoria).length,
  }));

  listaOperacional();
  const ordem = g.__cxLista!.ordem;
  const i = ordem.indexOf(id);

  const m = c.mobilizacao;
  return {
    id: c.id,
    nome: c.nome,
    empresa: empresaCurta(c.empresa_contrato),
    segmento: c.segmento,
    local: [c.municipio, c.uf].filter(Boolean).join("/"),
    nPontos: c.n_pontos_ativos,
    valorMensal: c.valor_mensal,
    vigencia: { fim: c.vigencia_fim, dias: c.dias_para_vigencia_fim, status: c.vigencia_status },
    score: Math.floor(c.score),
    faixa: c.faixa,
    limites: snap.meta.faixas.map((f) => ({ faixa: f.faixa, min: f.score_min })),
    perfil: c.perfil,
    fontes: c.fontes_relevantes,
    motivo: c.motivo_resumido,
    interpretacao: semDetalheDeModelo(c.interpretacao),
    agravantes: c.agravantes,
    cancelamento: c.cancelamento_em_andamento,
    evidencias,
    categorias,
    acoes: c.acoes,
    mobilizacao: m
      ? { tipo: m.tipo, setorLider: m.setor_lider, motivoLider: m.motivo_lider, prazo: m.prazo_triagem, alertaEm: m.alerta_em, papeis: m.papeis, notificados: m.setores_notificados }
      : null,
    comunicacao: c.comunicacao ?? null,
    pontoAfetado: pontoAfetado(c),
    incidentesAbertos: c.incidentes_abertos.map((x) => ({ ponto: pontoCurto(c.nome, x.ponto), nome: x.name, severidade: x.severity, desde: x.inicio, duracaoMin: x.duracao_min })),
    radar: c.radar_proativo.map((r) => ({ ponto: r.ponto_curto, municipio: r.municipio, alarmes: r.incidentes, abertos: r.incidentes_abertos, chamados: r.chamados, alarme: r.alarme_principal })),
    // Só os 15 mais críticos vão ao navegador (é o que a ficha mostra).
    pontos: [...c.pontos]
      .sort((a, b) => ORDEM_FAIXA[a.faixa] - ORDEM_FAIXA[b.faixa] || b.score - a.score)
      .slice(0, 15)
      .map((p) => ({
        id: p.id,
        nome: pontoCurto(c.nome, p.nome),
        municipio: p.municipio,
        faixa: p.faixa,
        score: Math.floor(p.score),
        incidentesAbertos: p.incidentes_abertos,
        chamadosAbertos: p.chamados_abertos,
        incidentes30d: p.metricas["30d"].incidentes,
        slaMin: p.sla_min,
      })),
    financeiro: { titulos: c.financeiro.titulos_atrasados, valor: c.financeiro.valor_atrasado, maiorAtraso: c.financeiro.maior_atraso_dias },
    semanas: { rotulos, series: series.map(({ nome, fonte, valores }) => ({ nome, fonte, valores })) },
    faturas,
    eventos: ultimos,
    vizinhos: { anterior: i > 0 ? ordem[i - 1] : null, proximo: i >= 0 && i < ordem.length - 1 ? ordem[i + 1] : null, posicao: i + 1, total: ordem.length },
  };
}

export type Faixa = "VERMELHO CRÍTICO" | "VERMELHO" | "AMARELO" | "VERDE";
export type Perfil = "Técnico" | "Financeiro" | "Relacionamento" | "Misto";
export type Grupo = "tecnico" | "financeiro" | "relacionamento" | "contexto";
export type Janela = "30d" | "60d" | "90d";

export const FAIXAS: Faixa[] = ["VERMELHO CRÍTICO", "VERMELHO", "AMARELO", "VERDE"];
export const PERFIS: Perfil[] = ["Técnico", "Financeiro", "Relacionamento", "Misto"];
export const JANELAS: Janela[] = ["30d", "60d", "90d"];

export interface Evidencia {
  fonte: string;
  grupo: Grupo;
  texto: string;
}

export interface Acao {
  acao: string;
  dono: string;
  prazo_dias: number;
  prazo: string;
}

export interface MetricasJanela {
  incidentes: number;
  incidentes_sev5: number;
  incidentes_sev45: number;
  indisponibilidade_min: number;
  estouros_sla_tecnico: number;
  chamados: number;
  chamados_tecnicos: number;
  chamados_repetidos: number;
  chamados_sla_violado: number;
  visitas_sem_resolucao: number;
  feedback_negativo: number;
  atraso_medio_pagamento_dias?: number;
  pct_titulos_pagos_com_atraso?: number;
}

export interface Ponto {
  id: number;
  nome: string;
  etiqueta: string;
  municipio: string;
  sla_min: number;
  score: number;
  faixa: Faixa;
  probabilidade_90d: number;
  fontes_relevantes: Perfil[];
  contribuicoes: Record<Grupo, number>;
  incidentes_abertos: number;
  chamados_abertos: number;
  consumo_sla_setor_min: Record<string, number>;
  sem_eventos_zabbix: boolean;
  metricas: Record<Janela, MetricasJanela>;
}

export interface IncidenteAberto {
  eventid: number;
  name: string;
  severity: number;
  ponto: string;
  ponto_id: number;
  inicio: string;
  duracao_min: number;
}

export interface Cenario {
  score: number;
  faixa: Faixa;
  prob: number;
}

export type VigenciaStatus = "vigente" | "a_vencer_90d" | "vencida_em_prorrogacao" | "sem_dado";

export interface Cliente {
  id: number;
  nome: string;
  razao_social: string;
  cnpj: string;
  segmento: "B2B" | "B2G";
  empresa_contrato: string;
  area_atuacao: string;
  sla_base: string;
  municipio: string;
  uf: string;
  n_pontos_ativos: number;
  valor_mensal: number;
  vigencia_fim: string | null;
  dias_para_vigencia_fim: number | null;
  vigencia_status: VigenciaStatus;
  score: number;
  faixa: Faixa;
  probabilidade_90d: number;
  probabilidade_modelo_cliente: number;
  probabilidade_max_ponto: number;
  origem_score: "cliente" | "ponto";
  perfil: Perfil;
  fontes_relevantes: Perfil[];
  agravantes: string[];
  contribuicoes: Record<Grupo, number>;
  cancelamento_em_andamento: boolean;
  pontos_em_risco: number;
  metricas: Record<Janela, MetricasJanela>;
  financeiro: {
    titulos_atrasados: number;
    valor_atrasado: number;
    maior_atraso_dias: number;
    atraso_medio_historico_dias: number;
    mediana_atraso_segmento_dias: number;
    quebra_pontualidade_dias: number;
  };
  incidentes_abertos: IncidenteAberto[];
  chamados_abertos: number;
  chamados_abertos_fora_prazo: number;
  motivo_resumido: string;
  cenarios: Record<string, Cenario>;
  evidencias: Evidencia[];
  interpretacao: string;
  acoes: Acao[];
  pontos: Ponto[];
  integracao_simulada?: unknown;
}

export interface ModeloInfo {
  modelo: string;
  validacao_holdout: Record<string, Record<string, number>>;
  n_total: number;
  positivos_total: number;
  taxa_base: number;
  n_features: number;
  importancia_grupos_queda_ap: Record<string, number>;
}

export interface Meta {
  data_corte: string;
  fuso: string;
  gerado_em: string;
  horizonte_dias: number;
  fontes: string[];
  aviso: string;
  faixas: { faixa: Faixa; score_min: number }[];
  score: string;
  cenarios: Record<string, string>;
  modelo: {
    cliente: ModeloInfo;
    ponto: ModeloInfo;
    agregado_holdout: Record<string, number>;
    agregacao: string;
  };
  taxa_base_cliente_90d: number;
  taxa_base_ponto_90d: number;
}

export interface Snapshot {
  meta: Meta;
  resumo: { incidentes_abertos_no_corte: number; pontos_ativos: number };
  clientes: Cliente[];
}

export interface EventoTimeline {
  fonte: "Zabbix" | "Bitrix24" | "Omie";
  tipo: "incidente" | "chamado" | "sla_estourado" | "vencimento" | "pagamento_atrasado" | "cancelamento";
  t: string;
  titulo: string;
  fim?: string | null;
  sev?: number;
  ponto?: string;
  ponto_id?: number;
  dur_min?: number;
  aberto?: boolean;
  prazo?: string;
  repetido?: boolean;
  sla_violado?: boolean;
  visita_sem_resolucao?: boolean;
  atraso_min?: number;
  valor?: number;
  status?: "pago_em_dia" | "pago_com_atraso" | "atrasado" | "a_vencer";
  dias_atraso?: number;
  pagamento?: string | null;
  etapa?: string;
}

export interface Timeline {
  meta: { inicio: string; fim: string; dias: number };
  clientes: Record<string, EventoTimeline[]>;
}

/** Linha enxuta enviada ao navegador na fila (sem pontos/métricas). */
export interface LinhaFila {
  id: number;
  nome: string;
  segmento: string;
  empresa: string;
  score: number;
  faixa: Faixa;
  perfil: Perfil;
  motivo: string;
  valor_mensal: number;
  vigencia_fim: string | null;
  dias_para_vigencia_fim: number | null;
  vigencia_status: VigenciaStatus;
  proxima_acao: Acao | null;
  n_acoes: number;
  cancelamento_em_andamento: boolean;
}

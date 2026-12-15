"use client";

import { unzipSync } from "fflate";
import { AlertCircle, CheckCircle2, FileSpreadsheet, LoaderCircle, Upload } from "lucide-react";
import { useState } from "react";

const MAX_FILE_BYTES = 30 * 1024 * 1024;
const MAX_BOOKS = 20;
const MAX_WORKBOOK_BYTES = 125 * 1024 * 1024;
const MAX_TOTAL_UNZIPPED_BYTES = 200 * 1024 * 1024;
const PREVIEW_ROWS = 5;
const PREVIEW_COLUMNS = 8;

const SCHEMAS: Record<string, string[]> = {
  bitrix_empresas: ["ID", "CNPJ", "Razão Social", "Segmento da Empresa", "Empresa do Contrato", "Status do Contrato", "SLA Base"],
  bitrix_pontos: ["ID", "Nome do Ponto", "Cliente (ID da empresa)", "Etiqueta", "Ponto Ativo", "SLA (Em minutos)"],
  bitrix_chamados_suporte: [
    "ID",
    "Título",
    "Etapa",
    "Cliente (ID da empresa)",
    "Pontos (ID do ponto)",
    "[Suporte] - Problema",
    "[Suporte] - Causa Raiz",
    "[Suporte] - Prazo (SLA)",
    "Data Criação do Ticket",
    "Data de fechamento",
    "[Suporte] Escalonamento",
  ],
  bitrix_cancelamentos: [
    "ID",
    "Etapa",
    "Cliente (ID da empresa)",
    "[Cancelamento] - Tipo de cancelamento",
    "[Cancelamento] - Pontos",
    "[Cancelamento] - Motivo do cancelamento",
    "Criado em",
  ],
  bitrix_faturamento: [
    "ID",
    "Cliente (ID da empresa)",
    "Vigência Início",
    "Vigência Fim",
    "Competência a Faturar",
    "Data Vencimento Fatura",
    "Quantidade de pontos faturados",
    "Número NFCom",
    "Valor Bruto da Nota",
  ],
  omie_clientes: ["codigo_cliente_omie", "cnpj_cpf"],
  omie_contas_receber: [
    "codigo_lancamento_omie",
    "codigo_cliente_fornecedor",
    "numero_documento_fiscal",
    "data_emissao",
    "data_vencimento",
    "data_pagamento",
    "valor_documento",
    "status_titulo",
  ],
  zabbix_eventos: [
    "eventid",
    "clock",
    "value",
    "acknowledged",
    "name",
    "severity",
    "r_eventid",
    "host_name",
    "tag_CODIGO_INTEGRACAO_PONTO_ACESSO",
  ],
};

type StatusArquivo = "compativel" | "atencao" | "erro";

interface Previa {
  cabecalhos: string[];
  linhas: string[][];
  totalColunas: number;
  totalLinhas: number;
  abas: string[];
  mensagem: string;
  status: StatusArquivo;
  faltantes: string[];
}

interface Relatorio {
  nome: string;
  status: StatusArquivo;
  previa?: Previa;
  mensagem?: string;
}

interface WorkbookEntrada {
  nome: string;
  dados: Uint8Array;
}

interface WorkbookPreview {
  abas: string[];
  cabecalhos: unknown[];
  linhas: unknown[][];
  totalLinhas: number;
}

interface WorkerReply {
  requestId: number;
  previa?: WorkbookPreview;
  erro?: string;
}

function nomeBase(path: string) {
  return path.split(/[\\/]/).pop()?.replace(/\.xlsx$/i, "").toLowerCase() ?? "";
}

function textoCelula(value: unknown) {
  if (value === null || value === undefined) return "";
  const text = value instanceof Date ? value.toLocaleString("pt-BR") : String(value);
  return text.length > 120 ? `${text.slice(0, 117)}…` : text;
}

function extrairWorkbooks(arquivo: File, bytes: Uint8Array): { workbooks: WorkbookEntrada[]; ignorados: number } {
  const nome = arquivo.name.toLowerCase();
  if (nome.endsWith(".xlsx")) return { workbooks: [{ nome: arquivo.name, dados: bytes }], ignorados: 0 };
  if (!nome.endsWith(".zip")) throw new Error("Selecione um arquivo .xlsx ou .zip.");

  let encontrados = 0;
  let ignorados = 0;
  let totalDescompactado = 0;
  let limite: string | null = null;
  const arquivos = unzipSync(bytes, {
    filter: (entrada) => {
      const base = entrada.name.split(/[\\/]/).pop() ?? entrada.name;
      if (entrada.name.endsWith("/") || !base.toLowerCase().endsWith(".xlsx") || base.startsWith("~$")) {
        ignorados += 1;
        return false;
      }

      encontrados += 1;
      if (encontrados > MAX_BOOKS) {
        limite = `O ZIP contém mais de ${MAX_BOOKS} planilhas XLSX.`;
        return false;
      }
      if (entrada.originalSize > MAX_WORKBOOK_BYTES) {
        limite = `A planilha ${base} excede o limite descompactado de 125 MB.`;
        return false;
      }
      if (totalDescompactado + entrada.originalSize > MAX_TOTAL_UNZIPPED_BYTES) {
        limite = "O conteúdo XLSX do ZIP excede o limite total descompactado de 200 MB.";
        return false;
      }

      totalDescompactado += entrada.originalSize;
      return true;
    },
  });

  if (limite) throw new Error(limite);
  const workbooks = Object.entries(arquivos).map(([nomeArquivo, dados]) => ({ nome: nomeArquivo, dados }));
  if (workbooks.length === 0) throw new Error("O ZIP não contém arquivos .xlsx para validar.");
  return { workbooks, ignorados };
}

function interpretarNoWorker(worker: Worker, entrada: WorkbookEntrada, requestId: number): Promise<WorkbookPreview> {
  const buffer = new ArrayBuffer(entrada.dados.byteLength);
  new Uint8Array(buffer).set(entrada.dados);

  return new Promise((resolve, reject) => {
    const encerrar = () => {
      worker.removeEventListener("message", receber);
      worker.removeEventListener("error", falha);
    };
    const receber = (event: MessageEvent<WorkerReply>) => {
      if (event.data.requestId !== requestId) return;
      encerrar();
      if (event.data.erro) reject(new Error(event.data.erro));
      else if (event.data.previa) resolve(event.data.previa);
      else reject(new Error("O leitor não retornou uma prévia."));
    };
    const falha = () => {
      encerrar();
      reject(new Error("Falha no leitor de planilhas."));
    };
    worker.addEventListener("message", receber);
    worker.addEventListener("error", falha);
    worker.postMessage({ requestId, buffer }, [buffer]);
  });
}

async function validarWorkbook(entrada: WorkbookEntrada, worker: Worker, requestId: number): Promise<Relatorio> {
  try {
    const previaArquivo = await interpretarNoWorker(worker, entrada, requestId);
    if (previaArquivo.cabecalhos.length === 0) {
      return { nome: entrada.nome, status: "erro", mensagem: "A primeira aba está vazia ou não pôde ser lida." };
    }

    const cabecalhos = previaArquivo.cabecalhos.map((value) => textoCelula(value).trim());
    while (cabecalhos.length > 0 && !cabecalhos[cabecalhos.length - 1]) cabecalhos.pop();
    const colunasValidas = cabecalhos.filter(Boolean);
    if (colunasValidas.length === 0) {
      return { nome: entrada.nome, status: "erro", mensagem: "Não encontrei cabeçalhos na primeira linha da primeira aba." };
    }

    const esperadas = SCHEMAS[nomeBase(entrada.nome)];
    const faltantes = esperadas?.filter((coluna) => !cabecalhos.includes(coluna)) ?? [];
    const duplicadas = colunasValidas.filter((coluna, index) => colunasValidas.indexOf(coluna) !== index);
    const vazias = cabecalhos.some((coluna) => !coluna);
    const linhas = previaArquivo.linhas
      .filter((linha) => linha.some((value) => value !== null && value !== undefined && String(value).trim() !== ""))
      .slice(0, PREVIEW_ROWS)
      .map((linha) => cabecalhos.slice(0, PREVIEW_COLUMNS).map((_, index) => textoCelula(linha[index])));

    const status: StatusArquivo = esperadas && faltantes.length === 0 && !duplicadas.length && !vazias ? "compativel" : "atencao";
    const mensagem = esperadas
      ? faltantes.length
        ? `Faltam colunas obrigatórias: ${faltantes.join(", ")}.`
        : duplicadas.length
          ? `Há cabeçalho(s) duplicado(s): ${[...new Set(duplicadas)].join(", ")}.`
          : vazias
            ? "Há cabeçalho(s) vazio(s)."
            : "Nome e colunas obrigatórias compatíveis com esta fonte."
      : "Arquivo lido, mas o nome não corresponde a uma das oito fontes conhecidas; não apliquei validação específica de colunas.";

    return {
      nome: entrada.nome,
      status,
      previa: {
        cabecalhos: cabecalhos.slice(0, PREVIEW_COLUMNS),
        linhas,
        totalColunas: colunasValidas.length,
        totalLinhas: previaArquivo.totalLinhas,
        abas: previaArquivo.abas,
        mensagem,
        status,
        faltantes,
      },
    };
  } catch {
    return {
      nome: entrada.nome,
      status: "erro",
      mensagem: "Não foi possível ler esta planilha. Verifique se o XLSX não está corrompido, protegido por senha ou em formato incompatível.",
    };
  }
}

const ROTULO_STATUS: Record<StatusArquivo, string> = {
  compativel: "Compatível",
  atencao: "Verificar estrutura",
  erro: "Não foi possível ler",
};

export function ValidadorPlanilhas() {
  const [relatorios, setRelatorios] = useState<Relatorio[]>([]);
  const [nomeArquivo, setNomeArquivo] = useState("");
  const [erro, setErro] = useState("");
  const [ignorados, setIgnorados] = useState(0);
  const [carregando, setCarregando] = useState(false);
  const [progresso, setProgresso] = useState("");

  const selecionarArquivo = async (arquivo: File) => {
    setNomeArquivo(arquivo.name);
    setRelatorios([]);
    setErro("");
    setIgnorados(0);
    setProgresso("");
    setCarregando(true);

    try {
      if (arquivo.size === 0) throw new Error("O arquivo está vazio.");
      if (arquivo.size > MAX_FILE_BYTES) throw new Error("O arquivo excede o limite de 30 MB.");

      const bytes = new Uint8Array(await arquivo.arrayBuffer());
      const { workbooks, ignorados: itensIgnorados } = extrairWorkbooks(arquivo, bytes);
      const novosRelatorios: Relatorio[] = [];
      const worker = new Worker(new URL("./planilhaPreview.worker.ts", import.meta.url), { type: "module" });
      try {
        for (const [index, workbook] of workbooks.entries()) {
          setProgresso(`Prévia ${index + 1} de ${workbooks.length}: ${workbook.nome}`);
          novosRelatorios.push(await validarWorkbook(workbook, worker, index + 1));
        }
      } finally {
        worker.terminate();
      }
      setRelatorios(novosRelatorios);
      setIgnorados(itensIgnorados);
    } catch (error) {
      setErro(error instanceof Error ? error.message : "Não foi possível processar o arquivo.");
    } finally {
      setCarregando(false);
    }
  };

  const totalCompativeis = relatorios.filter((relatorio) => relatorio.status === "compativel").length;
  const totalAtencao = relatorios.filter((relatorio) => relatorio.status === "atencao").length;
  const totalErros = relatorios.filter((relatorio) => relatorio.status === "erro").length;

  return (
    <section className="card overflow-hidden" aria-label="Validação de planilhas">
      <details>
        <summary className="flex cursor-pointer list-none items-center justify-between gap-4 px-4 py-4 sm:px-5">
          <span className="flex min-w-0 items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-accent">
              <FileSpreadsheet size={18} aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block font-semibold">Validar arquivos XLSX</span>
              <span className="block text-xs text-ink-2">Pré-visualize uma planilha ou um ZIP com várias planilhas.</span>
            </span>
          </span>
          <span className="hidden text-xs text-ink-2 sm:block">Somente no navegador · não altera a fila</span>
        </summary>

        <div className="border-t border-line px-4 py-4 sm:px-5">
          <p className="mb-4 max-w-3xl text-sm text-ink-2">
            Use apenas dados fictícios nesta fase. Os arquivos são lidos localmente para conferir abas, cabeçalhos e amostras. Nada é enviado ao servidor nem salvo, e o painel atual não é recalculado.
          </p>

          <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-surface px-4 py-2.5 text-sm font-medium shadow-sm transition-colors hover:bg-surface-2 focus-within:outline-2 focus-within:outline-accent">
            <input
              type="file"
              accept=".xlsx,.zip,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/zip"
              className="sr-only"
              disabled={carregando}
              onChange={(event) => {
                const arquivo = event.currentTarget.files?.[0];
                event.currentTarget.value = "";
                if (arquivo) void selecionarArquivo(arquivo);
              }}
            />
            {carregando ? <LoaderCircle size={16} className="animate-spin" aria-hidden /> : <Upload size={16} aria-hidden />}
            {carregando ? "Validando..." : "Selecionar XLSX ou ZIP"}
          </label>
          <span className="ml-3 text-xs text-ink-2">Limite: 30 MB por arquivo; ZIP: até 20 planilhas e 200 MB descompactados.</span>

          {erro && (
            <p className="mt-4 flex items-start gap-2 rounded-lg border border-critical/20 bg-critical/5 px-3 py-2 text-sm text-critical" role="alert">
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
              {erro}
            </p>
          )}

          {carregando && (
            <p className="mt-4 text-sm text-ink-2" role="status" aria-live="polite">
              {progresso || `Preparando ${nomeArquivo} localmente...`}
            </p>
          )}

          {relatorios.length > 0 && (
            <div className="mt-5 space-y-3" aria-live="polite">
              <p className="text-sm font-medium">
                {relatorios.length} planilha(s): {totalCompativeis} compatível(is), {totalAtencao} para verificar e {totalErros} com erro de leitura.
                {ignorados > 0 && <span className="font-normal text-ink-2"> {ignorados} item(ns) não XLSX foram ignorados.</span>}
              </p>
              {relatorios.map((relatorio, index) => (
                <details key={`${relatorio.nome}-${index}`} className="rounded-xl border border-border bg-surface" open={index === 0}>
                  <summary className="flex cursor-pointer list-none flex-wrap items-center justify-between gap-2 px-3 py-3">
                    <span className="flex min-w-0 items-center gap-2 text-sm font-medium">
                      {relatorio.status === "compativel" ? (
                        <CheckCircle2 size={16} className="shrink-0 text-good" aria-hidden />
                      ) : (
                        <AlertCircle size={16} className="shrink-0 text-warning" aria-hidden />
                      )}
                      <span className="truncate">{relatorio.nome}</span>
                    </span>
                    <span className="rounded-full bg-surface-2 px-2.5 py-1 text-xs">{ROTULO_STATUS[relatorio.status]}</span>
                  </summary>

                  <div className="border-t border-line px-3 py-3">
                    <p className="text-sm text-ink-2">{relatorio.previa?.mensagem ?? relatorio.mensagem}</p>
                    {relatorio.previa && (
                      <>
                        <p className="mt-2 text-xs text-ink-2">
                          Primeira aba: {relatorio.previa.abas[0] || "sem nome"} · {relatorio.previa.totalLinhas.toLocaleString("pt-BR")} linha(s) na área usada ·{" "}
                          {relatorio.previa.totalColunas} coluna(s)
                          {relatorio.previa.abas.length > 1 && <> · outras abas: {relatorio.previa.abas.slice(1).join(", ")}</>}
                        </p>
                        {relatorio.previa.abas.length > 1 && (
                          <p className="mt-1 text-xs text-ink-2">A validação de colunas e a prévia consideram a primeira aba, como na leitura atual do pipeline.</p>
                        )}
                        {relatorio.previa.cabecalhos.length > 0 && (
                          <div className="mt-3 overflow-x-auto rounded-lg border border-line">
                            <table className="min-w-full text-left text-xs">
                              <thead className="bg-surface-2">
                                <tr>
                                  {relatorio.previa.cabecalhos.map((cabecalho, coluna) => (
                                    <th key={`${cabecalho}-${coluna}`} className="whitespace-nowrap px-2.5 py-2 font-semibold">
                                      {cabecalho || "(vazio)"}
                                    </th>
                                  ))}
                                </tr>
                              </thead>
                              <tbody>
                                {relatorio.previa.linhas.map((linha, linhaIndex) => (
                                  <tr key={linhaIndex} className="border-t border-line">
                                    {relatorio.previa?.cabecalhos.map((_, coluna) => (
                                      <td key={coluna} className="max-w-56 truncate px-2.5 py-2" title={linha[coluna]}>
                                        {linha[coluna] || "—"}
                                      </td>
                                    ))}
                                  </tr>
                                ))}
                                {relatorio.previa.linhas.length === 0 && (
                                  <tr>
                                    <td colSpan={relatorio.previa.cabecalhos.length} className="px-2.5 py-3 text-ink-2">
                                      Sem linhas de dados para pré-visualizar.
                                    </td>
                                  </tr>
                                )}
                              </tbody>
                            </table>
                          </div>
                        )}
                        {relatorio.previa.totalColunas > PREVIEW_COLUMNS && (
                          <p className="mt-1 text-xs text-ink-2">Prévia limitada às primeiras {PREVIEW_COLUMNS} colunas.</p>
                        )}
                      </>
                    )}
                  </div>
                </details>
              ))}
            </div>
          )}
        </div>
      </details>
    </section>
  );
}

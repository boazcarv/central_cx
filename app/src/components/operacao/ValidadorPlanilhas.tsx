"use client";

import { unzipSync } from "fflate";
import {
  AlertCircle,
  CheckCircle2,
  FileArchive,
  FileSpreadsheet,
  Files,
  FolderOpen,
  LoaderCircle,
  Plus,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { useState } from "react";

import { SCHEMAS } from "@/lib/operacao/planilhaSchemas";

const MAX_FILE_BYTES = 30 * 1024 * 1024;
const MAX_BATCH_BYTES = 50 * 1024 * 1024;
const MAX_BATCH_FILES = 20;
const MAX_BOOKS = 20;
const MAX_WORKBOOK_BYTES = 125 * 1024 * 1024;
const MAX_TOTAL_UNZIPPED_BYTES = 200 * 1024 * 1024;
const PREVIEW_ROWS = 5;
const PREVIEW_COLUMNS = 8;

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

function formatarTamanho(bytes: number) {
  return bytes < 1024 * 1024 ? `${Math.max(1, Math.round(bytes / 1024))} KB` : `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function mensagemErroApi(resposta: unknown, fallback: string) {
  if (typeof resposta === "object" && resposta !== null && "erro" in resposta && typeof resposta.erro === "string") {
    return resposta.erro;
  }
  return fallback;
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
  const [erro, setErro] = useState("");
  const [ignorados, setIgnorados] = useState(0);
  const [carregando, setCarregando] = useState(false);
  const [progresso, setProgresso] = useState("");
  const [mensagemSalvamento, setMensagemSalvamento] = useState("");
  const [modalAberto, setModalAberto] = useState(false);
  const [arrastando, setArrastando] = useState(false);
  const [arquivosSelecionados, setArquivosSelecionados] = useState<File[]>([]);

  const adicionarArquivos = (novos: File[]) => {
    setErro("");
    const suportados = novos.filter((arquivo) => /\.(xlsx|zip)$/i.test(arquivo.name));
    const invalidos = novos.filter((arquivo) => !/\.(xlsx|zip)$/i.test(arquivo.name));
    if (invalidos.length > 0) setErro(`Formato não suportado: ${invalidos.map((arquivo) => arquivo.name).join(", ")}. Selecione .xlsx ou .zip.`);
    if (suportados.length === 0) return;

    const unicos = new Map(
      [...arquivosSelecionados, ...suportados].map((arquivo) => [`${arquivo.name}:${arquivo.size}:${arquivo.lastModified}`, arquivo]),
    );
    const lote = [...unicos.values()];
    const total = lote.reduce((soma, arquivo) => soma + arquivo.size, 0);
    if (lote.length > MAX_BATCH_FILES) {
      setErro(`Selecione no máximo ${MAX_BATCH_FILES} arquivos por vez.`);
      return;
    }
    if (total > MAX_BATCH_BYTES) {
      setErro("O tamanho combinado dos arquivos excede 50 MB.");
      return;
    }
    const maiores = lote.filter((arquivo) => arquivo.size > MAX_FILE_BYTES);
    if (maiores.length > 0) {
      setErro(`Cada arquivo deve ter até 30 MB: ${maiores.map((arquivo) => arquivo.name).join(", ")}.`);
      return;
    }

    setArquivosSelecionados(lote);
  };

  const validarSelecionados = async () => {
    if (arquivosSelecionados.length === 0 || carregando) return;
    setRelatorios([]);
    setErro("");
    setMensagemSalvamento("");
    setIgnorados(0);
    setProgresso("");
    setCarregando(true);

    let worker: Worker | null = null;
    const novosRelatorios: Relatorio[] = [];
    const workbooksParaSalvar: WorkbookEntrada[] = [];
    let totalIgnorados = 0;
    let requestId = 0;

    try {
      worker = new Worker(new URL("./planilhaPreview.worker.ts", import.meta.url), { type: "module" });
      for (const [arquivoIndex, arquivo] of arquivosSelecionados.entries()) {
        try {
          if (arquivo.size === 0) throw new Error("O arquivo está vazio.");
          const bytes = new Uint8Array(await arquivo.arrayBuffer());
          const { workbooks, ignorados: itensIgnorados } = extrairWorkbooks(arquivo, bytes);
          totalIgnorados += itensIgnorados;
          workbooksParaSalvar.push(...workbooks);
          for (const [workbookIndex, workbook] of workbooks.entries()) {
            setProgresso(
              `Arquivo ${arquivoIndex + 1} de ${arquivosSelecionados.length} · planilha ${workbookIndex + 1} de ${workbooks.length}: ${workbook.nome}`,
            );
            novosRelatorios.push(await validarWorkbook(workbook, worker, ++requestId));
          }
        } catch (error) {
          novosRelatorios.push({
            nome: arquivo.name,
            status: "erro",
            mensagem: error instanceof Error ? error.message : "Não foi possível processar este arquivo.",
          });
        }
      }

      if (novosRelatorios.some((relatorio) => relatorio.status !== "compativel") || novosRelatorios.length !== workbooksParaSalvar.length) {
        setRelatorios(novosRelatorios);
        setErro("Nenhum arquivo foi salvo. Corrija ou remova as planilhas incompatíveis e tente novamente.");
        setArquivosSelecionados([]);
        setModalAberto(false);
        return;
      }

      const formData = new FormData();
      for (const workbook of workbooksParaSalvar) {
        const buffer = new ArrayBuffer(workbook.dados.byteLength);
        new Uint8Array(buffer).set(workbook.dados);
        formData.append("files", new File([buffer], workbook.nome, { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
      }

      setProgresso("Enviando planilhas validadas para data\\raw...");
      const response = await fetch("/api/operacao/planilhas", { method: "POST", body: formData });
      const payload: unknown = await response.json();
      if (!response.ok) throw new Error(mensagemErroApi(payload, "Não foi possível salvar as planilhas em data\\raw."));

      setRelatorios(novosRelatorios);
      setIgnorados(totalIgnorados);
      setMensagemSalvamento(`${workbooksParaSalvar.length} planilha(s) salva(s) em data\\raw. O painel não foi recalculado.`);
      setArquivosSelecionados([]);
      setModalAberto(false);
    } catch (error) {
      setErro(error instanceof Error ? error.message : "Não foi possível processar o arquivo.");
    } finally {
      worker?.terminate();
      setCarregando(false);
    }
  };

  const removerArquivo = (arquivoRemover: File) => {
    setArquivosSelecionados((atuais) =>
      atuais.filter(
        (arquivo) =>
          arquivo.name !== arquivoRemover.name ||
          arquivo.size !== arquivoRemover.size ||
          arquivo.lastModified !== arquivoRemover.lastModified,
      ),
    );
  };

  const totalCompativeis = relatorios.filter((relatorio) => relatorio.status === "compativel").length;
  const totalAtencao = relatorios.filter((relatorio) => relatorio.status === "atencao").length;
  const totalErros = relatorios.filter((relatorio) => relatorio.status === "erro").length;

  return (
    <>
      <section className="card overflow-hidden" aria-label="Validação de planilhas">
        <header className="flex flex-wrap items-center justify-between gap-4 px-4 py-4 sm:px-5">
          <span className="flex min-w-0 items-center gap-3">
            <span className="flex size-9 shrink-0 items-center justify-center rounded-lg bg-surface-2 text-accent">
              <FileSpreadsheet size={18} aria-hidden />
            </span>
            <span className="min-w-0">
              <span className="block font-semibold">Enviar arquivos XLSX</span>
              <span className="block text-xs text-ink-2">Valide XLSX ou ZIP e salve as planilhas compatíveis em data\raw.</span>
            </span>
          </span>
          <button
            type="button"
            disabled={carregando}
            onClick={() => {
              setErro("");
              setArquivosSelecionados([]);
              setModalAberto(true);
            }}
            className="inline-flex items-center gap-2 rounded-lg bg-ink px-3.5 py-2.5 text-sm font-medium text-surface transition-opacity hover:opacity-85 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Plus size={16} aria-hidden />
            Adicionar arquivos
          </button>
        </header>

        <div className="border-t border-line px-4 py-4 sm:px-5">
          <p className="text-sm text-ink-2">Use apenas dados fictícios. Planilhas compatíveis são salvas em data\raw; nenhum arquivo é enviado às integrações nem recalcula o painel.</p>
          {mensagemSalvamento && (
            <p className="mt-3 rounded-lg border border-good/20 bg-good/5 px-3 py-2 text-sm text-good" role="status">
              {mensagemSalvamento}
            </p>
          )}
          {erro && !modalAberto && (
            <p className="mt-3 flex items-start gap-2 rounded-lg border border-critical/20 bg-critical/5 px-3 py-2 text-sm text-critical" role="alert">
              <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
              {erro}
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
      </section>

      {modalAberto && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-[#080a0f]/80 p-4 backdrop-blur-md"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget && !carregando) setModalAberto(false);
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-labelledby="planilhas-dialog-title"
            tabIndex={-1}
            onKeyDown={(event) => {
              if (event.key === "Escape" && !carregando) setModalAberto(false);
            }}
            className="w-full max-w-3xl rounded-2xl border border-white/10 bg-[#15171d] p-5 text-white shadow-2xl sm:p-7"
          >
            <header className="mb-5 flex items-start justify-between gap-4">
              <div>
                <h2 id="planilhas-dialog-title" className="text-lg font-semibold">Adicionar planilhas</h2>
                <p className="mt-1 text-sm text-white/60">Escolha XLSX e ZIP; planilhas compatíveis serão salvas em data\raw.</p>
              </div>
              <button
                type="button"
                aria-label="Fechar janela"
                disabled={carregando}
                onClick={() => setModalAberto(false)}
                className="rounded-lg p-2 text-white/60 transition-colors hover:bg-white/10 hover:text-white disabled:opacity-40"
              >
                <X size={18} aria-hidden />
              </button>
            </header>

            <div
              onDragOver={(event) => {
                event.preventDefault();
                setArrastando(true);
              }}
              onDragLeave={() => setArrastando(false)}
              onDrop={(event) => {
                event.preventDefault();
                setArrastando(false);
                adicionarArquivos(Array.from(event.dataTransfer.files));
              }}
              className={`flex min-h-64 flex-col items-center justify-center rounded-xl border-2 border-dashed px-5 py-8 text-center transition-colors sm:min-h-72 ${
                arrastando ? "border-blue-300 bg-blue-400/15" : "border-blue-500/80 bg-blue-500/[0.04]"
              }`}
            >
              <span className="mb-4 flex items-center gap-4 text-blue-400">
                <FileSpreadsheet size={25} aria-hidden />
                <Files size={30} aria-hidden />
                <FolderOpen size={27} aria-hidden />
              </span>
              <p className="text-lg font-semibold text-blue-100">Solte os arquivos aqui</p>
              <p className="mt-1 text-sm text-white/55">ou clique abaixo para procurar no computador</p>
              <label className="mt-5 inline-flex cursor-pointer items-center gap-2 rounded-lg bg-blue-500 px-4 py-2.5 text-sm font-medium text-white transition-colors hover:bg-blue-400 focus-within:outline-2 focus-within:outline-offset-2 focus-within:outline-blue-300">
                <input
                  type="file"
                  multiple
                  accept=".xlsx,.zip,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/zip"
                  className="sr-only"
                  disabled={carregando}
                  onChange={(event) => {
                    adicionarArquivos(Array.from(event.currentTarget.files ?? []));
                    event.currentTarget.value = "";
                  }}
                />
                <Upload size={16} aria-hidden />
                Selecionar arquivos
              </label>
              <p className="mt-4 text-xs text-white/45">.xlsx ou .zip · até 20 arquivos · 30 MB por arquivo · 50 MB por lote · duplicados são recusados</p>
            </div>

            {erro && (
              <p className="mt-4 flex items-start gap-2 rounded-lg border border-red-400/30 bg-red-400/10 px-3 py-2 text-sm text-red-200" role="alert">
                <AlertCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
                {erro}
              </p>
            )}

            {arquivosSelecionados.length > 0 && (
              <div className="mt-4 rounded-xl border border-white/10 bg-white/[0.03] p-3">
                <div className="mb-2 flex items-center justify-between gap-3">
                  <h3 className="text-sm font-medium">{arquivosSelecionados.length} arquivo(s) selecionado(s)</h3>
                  <span className="text-xs text-white/50">{formatarTamanho(arquivosSelecionados.reduce((soma, arquivo) => soma + arquivo.size, 0))}</span>
                </div>
                <ul className="max-h-36 space-y-1 overflow-y-auto">
                  {arquivosSelecionados.map((arquivo) => {
                    const zip = arquivo.name.toLowerCase().endsWith(".zip");
                    const Icone = zip ? FileArchive : FileSpreadsheet;
                    return (
                      <li key={`${arquivo.name}:${arquivo.size}:${arquivo.lastModified}`} className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-white/5">
                        <Icone size={15} className="shrink-0 text-blue-300" aria-hidden />
                        <span className="min-w-0 flex-1 truncate">{arquivo.name}</span>
                        <span className="shrink-0 text-xs text-white/45">{formatarTamanho(arquivo.size)}</span>
                        <button
                          type="button"
                          aria-label={`Remover ${arquivo.name}`}
                          disabled={carregando}
                          onClick={() => removerArquivo(arquivo)}
                          className="rounded-md p-1 text-white/45 hover:bg-white/10 hover:text-white disabled:opacity-40"
                        >
                          <Trash2 size={14} aria-hidden />
                        </button>
                      </li>
                    );
                  })}
                </ul>
              </div>
            )}

            {carregando && (
              <p className="mt-4 flex items-center gap-2 text-sm text-blue-100" role="status" aria-live="polite">
                <LoaderCircle size={15} className="animate-spin" aria-hidden />
                {progresso || "Preparando a prévia..."}
              </p>
            )}

            <footer className="mt-5 flex flex-wrap justify-end gap-2">
              <button
                type="button"
                disabled={carregando}
                onClick={() => {
                  setArquivosSelecionados([]);
                  setErro("");
                  setModalAberto(false);
                }}
                className="rounded-lg border border-white/15 px-4 py-2 text-sm text-white/75 transition-colors hover:bg-white/5 disabled:opacity-40"
              >
                Cancelar
              </button>
              <button
                type="button"
                disabled={carregando || arquivosSelecionados.length === 0}
                onClick={() => void validarSelecionados()}
                className="inline-flex items-center gap-2 rounded-lg bg-blue-500 px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-blue-400 disabled:cursor-not-allowed disabled:opacity-40"
              >
                {carregando && <LoaderCircle size={15} className="animate-spin" aria-hidden />}
                {carregando ? "Validando e salvando..." : `Validar e salvar ${arquivosSelecionados.length} arquivo(s)`}
              </button>
            </footer>
          </div>
        </div>
      )}
    </>
  );
}

"use client";

import { unzipSync } from "fflate";
import { AnimatePresence, motion } from "framer-motion";
import { AlertCircle, CheckCircle2, ChevronDown, FileArchive, FileSpreadsheet, LoaderCircle, Trash2, Upload, X } from "lucide-react";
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

/** Abertura da gaveta: só opacidade/transform, < 200 ms. */
const GAVETA = { duration: 0.15, ease: [0.2, 0, 0, 1] } as const;

const COR_STATUS: Record<StatusArquivo, string> = {
  compativel: "text-emerald-300",
  atencao: "text-amber-300",
  erro: "text-red-300",
};

/**
 * "Importar .xlsx" da sidebar operacional: item no mesmo estilo da navegação que abre, logo abaixo,
 * uma gaveta compacta da largura do botão. Lê XLSX/ZIP num worker, valida nome e colunas contra
 * `planilhaSchemas.ts` e só envia a `/api/operacao/planilhas` quando todas forem compatíveis.
 */
export function ValidadorPlanilhas() {
  const [relatorios, setRelatorios] = useState<Relatorio[]>([]);
  const [erro, setErro] = useState("");
  const [ignorados, setIgnorados] = useState(0);
  const [carregando, setCarregando] = useState(false);
  const [progresso, setProgresso] = useState("");
  const [mensagemSalvamento, setMensagemSalvamento] = useState("");
  const [aberta, setAberta] = useState(false);
  const [arrastando, setArrastando] = useState(false);
  const [arquivosSelecionados, setArquivosSelecionados] = useState<File[]>([]);

  const adicionarArquivos = (novos: File[]) => {
    setErro("");
    setRelatorios([]);
    setIgnorados(0);
    setMensagemSalvamento("");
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
            setProgresso(`Arquivo ${arquivoIndex + 1}/${arquivosSelecionados.length} · planilha ${workbookIndex + 1}/${workbooks.length}`);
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

      setIgnorados(totalIgnorados);
      if (novosRelatorios.some((relatorio) => relatorio.status !== "compativel") || novosRelatorios.length !== workbooksParaSalvar.length) {
        setRelatorios(novosRelatorios);
        setErro("Nada foi salvo. Corrija ou remova as planilhas incompatíveis e tente de novo.");
        setArquivosSelecionados([]);
        return;
      }

      const formData = new FormData();
      for (const workbook of workbooksParaSalvar) {
        const buffer = new ArrayBuffer(workbook.dados.byteLength);
        new Uint8Array(buffer).set(workbook.dados);
        formData.append("files", new File([buffer], workbook.nome, { type: "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" }));
      }

      setProgresso("Enviando para data\\raw…");
      const response = await fetch("/api/operacao/planilhas", { method: "POST", body: formData });
      const payload: unknown = await response.json();
      if (!response.ok) throw new Error(mensagemErroApi(payload, "Não foi possível salvar as planilhas em data\\raw."));

      setRelatorios(novosRelatorios);
      setMensagemSalvamento(`${workbooksParaSalvar.length} planilha(s) salva(s) em data\\raw. O painel não foi recalculado.`);
      setArquivosSelecionados([]);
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

  return (
    <div className="min-w-0">
      <button
        type="button"
        aria-expanded={aberta}
        aria-controls="gaveta-planilhas"
        onClick={() => setAberta((v) => !v)}
        className={`relative flex w-full items-center gap-2.5 whitespace-nowrap rounded-lg px-3 py-2 text-sm transition-colors ${
          aberta ? "bg-surface-2 font-medium text-ink ring-1 ring-inset ring-white/10" : "text-ink-2 hover:bg-white/5 hover:text-ink"
        }`}
      >
        <FileSpreadsheet size={16} aria-hidden />
        <span className="flex-1 text-left">Importar .xlsx</span>
        {carregando ? (
          <LoaderCircle size={14} className="animate-spin text-ink-3" aria-hidden />
        ) : (
          <ChevronDown size={14} className={`text-ink-3 transition-transform duration-150 ${aberta ? "rotate-180" : ""}`} aria-hidden />
        )}
      </button>

      <AnimatePresence initial={false}>
        {aberta && (
          <motion.div
            id="gaveta-planilhas"
            key="gaveta"
            initial={{ opacity: 0, y: -4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={GAVETA}
            className="mt-1 space-y-2 rounded-lg border border-white/10 bg-surface p-2"
          >
            <label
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
              className={`flex cursor-pointer items-center gap-2 rounded-md border border-dashed px-2.5 py-2 text-xs transition-colors focus-within:outline-2 focus-within:outline-offset-1 focus-within:outline-[#3B82F6] ${
                arrastando ? "border-[#3B82F6] bg-[#3B82F6]/10 text-ink" : "border-white/15 text-ink-2 hover:bg-surface-hover hover:text-ink"
              } ${carregando ? "pointer-events-none opacity-50" : ""}`}
            >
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
              <Upload size={14} className="shrink-0" aria-hidden />
              <span className="min-w-0">
                <span className="block font-medium">Escolher arquivos</span>
                <span className="block text-[10px] text-ink-3">.xlsx ou .zip · arraste aqui</span>
              </span>
            </label>

            {arquivosSelecionados.length > 0 && (
              <ul className="max-h-32 space-y-0.5 overflow-y-auto">
                {arquivosSelecionados.map((arquivo) => {
                  const Icone = arquivo.name.toLowerCase().endsWith(".zip") ? FileArchive : FileSpreadsheet;
                  return (
                    <li
                      key={`${arquivo.name}:${arquivo.size}:${arquivo.lastModified}`}
                      className="flex items-center gap-1.5 rounded-md px-1.5 py-1 text-xs hover:bg-surface-hover"
                      title={`${arquivo.name} · ${formatarTamanho(arquivo.size)}`}
                    >
                      <Icone size={13} className="shrink-0 text-ink-3" aria-hidden />
                      <span className="min-w-0 flex-1 truncate text-ink">{arquivo.name}</span>
                      <span className="shrink-0 text-[10px] text-ink-3">{formatarTamanho(arquivo.size)}</span>
                      <button
                        type="button"
                        aria-label={`Remover ${arquivo.name}`}
                        disabled={carregando}
                        onClick={() => removerArquivo(arquivo)}
                        className="shrink-0 rounded p-0.5 text-ink-3 hover:bg-white/10 hover:text-ink disabled:opacity-40"
                      >
                        <Trash2 size={12} aria-hidden />
                      </button>
                    </li>
                  );
                })}
              </ul>
            )}

            <button
              type="button"
              disabled={carregando || arquivosSelecionados.length === 0}
              onClick={() => void validarSelecionados()}
              className="flex w-full items-center justify-center gap-1.5 rounded-md bg-[#3B82F6] px-2.5 py-1.5 text-xs font-medium text-white transition-colors hover:bg-[#2563EB] active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-40 disabled:hover:bg-[#3B82F6]"
            >
              {carregando && <LoaderCircle size={13} className="animate-spin" aria-hidden />}
              {carregando ? "Validando…" : arquivosSelecionados.length > 1 ? `Importar ${arquivosSelecionados.length} arquivos` : "Importar"}
            </button>

            {carregando && progresso && (
              <p className="truncate text-[10px] text-ink-3" role="status" aria-live="polite" title={progresso}>
                {progresso}
              </p>
            )}

            {mensagemSalvamento && (
              <p className="flex items-start gap-1.5 rounded-md border border-emerald-500/30 bg-emerald-500/15 px-2 py-1.5 text-[11px] leading-snug text-emerald-300" role="status">
                <CheckCircle2 size={13} className="mt-px shrink-0" aria-hidden />
                {mensagemSalvamento}
              </p>
            )}

            {erro && (
              <p className="flex items-start gap-1.5 rounded-md border border-red-500/30 bg-red-500/15 px-2 py-1.5 text-[11px] leading-snug text-red-300" role="alert">
                <AlertCircle size={13} className="mt-px shrink-0" aria-hidden />
                <span className="min-w-0 flex-1">{erro}</span>
                <button type="button" aria-label="Dispensar aviso" onClick={() => setErro("")} className="shrink-0 rounded p-0.5 hover:bg-white/10">
                  <X size={11} aria-hidden />
                </button>
              </p>
            )}

            {relatorios.length > 0 && (
              <section aria-live="polite" className="space-y-1 border-t border-white/10 pt-2">
                <p className="text-[10px] text-ink-3">
                  {totalCompativeis}/{relatorios.length} compatível(is)
                  {ignorados > 0 && ` · ${ignorados} item(ns) não XLSX ignorado(s)`}
                </p>
                <ul className="max-h-48 space-y-1 overflow-y-auto">
                  {relatorios.map((relatorio, index) => {
                    const Icone = relatorio.status === "compativel" ? CheckCircle2 : AlertCircle;
                    const previa = relatorio.previa;
                    return (
                      <li key={`${relatorio.nome}-${index}`}>
                        <details className="group rounded-md border border-white/10 bg-plane/40">
                          <summary className="flex cursor-pointer list-none items-center gap-1.5 rounded-md px-1.5 py-1 text-xs hover:bg-surface-hover">
                            <Icone size={13} className={`shrink-0 ${COR_STATUS[relatorio.status]}`} aria-hidden />
                            <span className="min-w-0 flex-1 truncate text-ink" title={relatorio.nome}>
                              {nomeBase(relatorio.nome) || relatorio.nome}
                            </span>
                            <span className={`shrink-0 text-[10px] ${COR_STATUS[relatorio.status]}`}>{ROTULO_STATUS[relatorio.status]}</span>
                          </summary>
                          <div className="space-y-1 border-t border-white/10 px-1.5 py-1.5 text-[11px] leading-snug">
                            <p className="text-ink-2">{previa?.mensagem ?? relatorio.mensagem}</p>
                            {previa && (
                              <p className="text-[10px] text-ink-3">
                                {previa.abas[0] || "sem nome"} · {previa.totalLinhas.toLocaleString("pt-BR")} linha(s) · {previa.totalColunas} coluna(s)
                              </p>
                            )}
                          </div>
                        </details>
                      </li>
                    );
                  })}
                </ul>
              </section>
            )}

            <p className="text-[10px] leading-snug text-ink-3">Dados fictícios; salva em data\raw, sem envio externo nem recálculo do painel.</p>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

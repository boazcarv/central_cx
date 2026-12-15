import { constants } from "node:fs";
import { mkdir, open, readdir, unlink } from "node:fs/promises";
import path from "node:path";

import { NextResponse, type NextRequest } from "next/server";
import * as XLSX from "xlsx";

import { COOKIE_SESSAO, lerToken } from "@/lib/auth";
import { SCHEMAS } from "@/lib/operacao/planilhaSchemas";

export const runtime = "nodejs";

const MAX_FILES = 20;
const MAX_WORKBOOK_BYTES = 125 * 1024 * 1024;
const MAX_BATCH_BYTES = 200 * 1024 * 1024;
const RAW_DIRECTORY = path.resolve(process.cwd(), "..", "data", "raw");

interface WorkbookToSave {
  name: string;
  path: string;
  buffer: Buffer;
}

function isNodeError(error: unknown): error is NodeJS.ErrnoException {
  return error instanceof Error && "code" in error;
}

function erro(erro: string, status: number) {
  return NextResponse.json({ erro }, { status });
}

function validarPlanilha(nome: string, buffer: Buffer): string | null {
  try {
    const workbook = XLSX.read(buffer, { type: "buffer", sheets: [0], sheetRows: 1 });
    const primeiraAba = workbook.SheetNames[0];
    const worksheet = primeiraAba ? workbook.Sheets[primeiraAba] : undefined;
    if (!worksheet) return "A primeira aba está vazia ou não pôde ser lida.";

    const rows = XLSX.utils.sheet_to_json<unknown[]>(worksheet, {
      header: 1,
      raw: false,
      defval: "",
      blankrows: false,
    });
    const cabecalhos = (rows[0] ?? []).map((value) => String(value ?? "").trim());
    const esperadas = SCHEMAS[nome];
    const faltantes = esperadas.filter((coluna) => !cabecalhos.includes(coluna));
    const duplicadas = cabecalhos.filter((coluna, index) => coluna && cabecalhos.indexOf(coluna) !== index);

    if (faltantes.length > 0) return `Faltam colunas obrigatórias: ${faltantes.join(", ")}.`;
    if (duplicadas.length > 0) return `Há cabeçalho(s) duplicado(s): ${[...new Set(duplicadas)].join(", ")}.`;
    if (cabecalhos.some((coluna) => !coluna)) return "Há cabeçalho(s) vazio(s).";
    return null;
  } catch {
    return "O conteúdo não pôde ser interpretado como uma planilha XLSX.";
  }
}

export async function POST(request: NextRequest) {
  const perfil = await lerToken(request.cookies.get(COOKIE_SESSAO)?.value);
  if (perfil !== "operacional") return erro("Somente o perfil operacional pode salvar planilhas.", 403);

  const contentLength = Number(request.headers.get("content-length"));
  if (Number.isFinite(contentLength) && contentLength > MAX_BATCH_BYTES + 1024 * 1024) {
    return erro("O lote excede o limite descompactado de 200 MB.", 413);
  }

  let formData: FormData;
  try {
    formData = await request.formData();
  } catch (error) {
    console.error("Falha ao ler o envio multipart de planilhas.", error);
    return erro("O envio não pôde ser lido. Tente novamente com arquivos XLSX ou ZIP válidos.", 400);
  }

  const entries = formData.getAll("files");
  if (entries.length === 0 || entries.some((entry) => typeof entry === "string")) {
    return erro("Envie pelo menos uma planilha XLSX validada.", 400);
  }
  if (entries.length > MAX_FILES) return erro(`Envie no máximo ${MAX_FILES} planilhas por lote.`, 413);

  const planilhas: WorkbookToSave[] = [];
  const nomesDoLote = new Set<string>();
  let totalBytes = 0;

  for (const entry of entries) {
    if (!(entry instanceof File) || entry.size === 0) return erro("O lote contém um arquivo vazio ou inválido.", 400);
    if (entry.size > MAX_WORKBOOK_BYTES) return erro(`${entry.name} excede o limite descompactado de 125 MB.`, 413);
    totalBytes += entry.size;
    if (totalBytes > MAX_BATCH_BYTES) return erro("O lote excede o limite descompactado de 200 MB.", 413);

    const basename = entry.name.split(/[\\/]/).pop() ?? "";
    const key = basename.replace(/\.xlsx$/i, "").toLowerCase();
    if (!basename.toLowerCase().endsWith(".xlsx") || !SCHEMAS[key]) {
      return erro(`${basename || "Arquivo"} não corresponde ao nome de uma das oito fontes XLSX conhecidas.`, 400);
    }
    if (nomesDoLote.has(key)) return erro(`O lote contém mais de uma planilha para ${key}.`, 409);
    nomesDoLote.add(key);

    const buffer = Buffer.from(await entry.arrayBuffer());
    const problema = validarPlanilha(key, buffer);
    if (problema) return erro(`${key}.xlsx: ${problema}`, 422);

    planilhas.push({ name: `${key}.xlsx`, path: path.join(RAW_DIRECTORY, `${key}.xlsx`), buffer });
  }

  try {
    await mkdir(RAW_DIRECTORY, { recursive: true });
    const existentes = new Set((await readdir(/*turbopackIgnore: true*/ RAW_DIRECTORY)).map((name) => name.toLowerCase()));
    const conflitos = planilhas.filter((planilha) => existentes.has(planilha.name.toLowerCase()));
    if (conflitos.length > 0) {
      return erro(`Já existe em data\\raw: ${conflitos.map((planilha) => planilha.name).join(", ")}. Nenhum arquivo foi substituído.`, 409);
    }
  } catch (error) {
    console.error("Falha ao preparar a pasta data/raw para receber planilhas.", error);
    return erro("Não foi possível acessar a pasta data\\raw.", 500);
  }

  const criados: string[] = [];
  try {
    for (const planilha of planilhas) {
      const handle = await open(/*turbopackIgnore: true*/ planilha.path, constants.O_WRONLY | constants.O_CREAT | constants.O_EXCL, 0o600);
      criados.push(planilha.path);
      try {
        await handle.writeFile(planilha.buffer);
      } finally {
        await handle.close();
      }
    }
  } catch (error) {
    const limpeza = await Promise.allSettled(criados.map((filePath) => unlink(filePath)));
    for (const resultado of limpeza) {
      if (resultado.status === "rejected") console.error("Falha ao remover um arquivo parcial de data/raw.", resultado.reason);
    }
    if (isNodeError(error) && error.code === "EEXIST") {
      return erro("Um arquivo com o mesmo nome foi salvo em data\\raw durante o envio. Nenhum arquivo foi substituído.", 409);
    }
    console.error("Falha ao salvar planilhas em data/raw.", error);
    return erro("Ocorreu uma falha ao salvar as planilhas. Verifique a pasta data\\raw e tente novamente.", 500);
  }

  return NextResponse.json({
    destino: "data\\raw",
    salvos: planilhas.map((planilha) => planilha.name),
  });
}

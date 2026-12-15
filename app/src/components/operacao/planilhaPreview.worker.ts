import * as XLSX from "xlsx";

interface ParseRequest {
  requestId: number;
  buffer: ArrayBuffer;
}

interface PreviewWorkbook {
  abas: string[];
  cabecalhos: unknown[];
  linhas: unknown[][];
  totalLinhas: number;
}

interface ParseReply {
  requestId: number;
  previa?: PreviewWorkbook;
  erro?: string;
}

function isParseRequest(value: unknown): value is ParseRequest {
  return (
    typeof value === "object" &&
    value !== null &&
    "requestId" in value &&
    typeof value.requestId === "number" &&
    "buffer" in value &&
    value.buffer instanceof ArrayBuffer
  );
}

self.addEventListener("message", (event: MessageEvent) => {
  if (!isParseRequest(event.data)) return;

  const { requestId, buffer } = event.data;
  try {
    const workbook = XLSX.read(new Uint8Array(buffer), {
      type: "array",
      sheets: [0],
      sheetRows: 6,
      cellDates: true,
    });
    const aba = workbook.SheetNames[0];
    const worksheet = aba ? workbook.Sheets[aba] : undefined;
    if (!worksheet) throw new Error("A primeira aba não pôde ser encontrada.");

    const rows = XLSX.utils.sheet_to_json<unknown[]>(worksheet, {
      header: 1,
      raw: false,
      defval: "",
      blankrows: false,
    });
    const ref = worksheet["!fullref"] ?? worksheet["!ref"];
    let totalLinhas = Math.max(0, rows.length - 1);
    if (typeof ref === "string") {
      const range = XLSX.utils.decode_range(ref);
      totalLinhas = Math.max(0, range.e.r - range.s.r);
    }
    const reply: ParseReply = {
      requestId,
      previa: {
        abas: workbook.SheetNames,
        cabecalhos: rows[0] ?? [],
        linhas: rows.slice(1, 6),
        totalLinhas,
      },
    };
    self.postMessage(reply);
  } catch {
    self.postMessage({ requestId, erro: "O arquivo não pôde ser interpretado como uma planilha XLSX." } satisfies ParseReply);
  }
});

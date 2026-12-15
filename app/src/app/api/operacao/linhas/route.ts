import { NextResponse } from "next/server";

import { listaOperacional } from "@/lib/adapters/cxAdapter";

/** Linhas enxutas da faixa Verde, carregadas sob demanda pela fila operacional (sem dados de modelo). */
export function GET() {
  return NextResponse.json(
    listaOperacional().filter((l) => l.faixa === "VERDE"),
    { headers: { "Cache-Control": "private, max-age=300" } },
  );
}

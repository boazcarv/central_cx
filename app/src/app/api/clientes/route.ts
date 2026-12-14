import { filtrarClientes, linhaFila, ordenar, parseFiltros, parseOrdem } from "@/lib/data";

const POR_PAGINA = 50;

export async function GET(req: Request) {
  const sp = Object.fromEntries(new URL(req.url).searchParams);
  const { ordem, dir, pagina } = parseOrdem(sp);
  const lista = ordenar(filtrarClientes(parseFiltros(sp)), ordem, dir);
  return Response.json({
    total: lista.length,
    pagina,
    por_pagina: POR_PAGINA,
    itens: lista.slice((pagina - 1) * POR_PAGINA, pagina * POR_PAGINA).map(linhaFila),
  });
}

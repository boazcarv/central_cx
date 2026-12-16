import { getCliente } from "@/lib/data";

/** Devolve o payload SIMULADO. Não há envio ao Bitrix24 nesta fase. */
export async function GET(_req: Request, ctx: RouteContext<"/api/clientes/[id]/bitrix-payload">) {
  const c = getCliente(Number((await ctx.params).id));
  if (!c) return Response.json({ erro: "cliente não encontrado" }, { status: 404 });
  return Response.json(c.integracao_simulada ?? { simulado: true, observacao: "Cliente Verde fora do radar proativo: nenhum card é criado." });
}

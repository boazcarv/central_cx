import { getCliente, getTimeline } from "@/lib/data";

export async function GET(_req: Request, ctx: RouteContext<"/api/clientes/[id]/timeline">) {
  const id = Number((await ctx.params).id);
  if (!getCliente(id)) return Response.json({ erro: "cliente não encontrado" }, { status: 404 });
  return Response.json(getTimeline(id));
}

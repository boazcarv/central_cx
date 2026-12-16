import { getCliente } from "@/lib/data";

export async function GET(_req: Request, ctx: RouteContext<"/api/clientes/[id]">) {
  const c = getCliente(Number((await ctx.params).id));
  return c ? Response.json(c) : Response.json({ erro: "cliente não encontrado" }, { status: 404 });
}

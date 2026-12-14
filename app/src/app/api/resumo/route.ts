import { filtrarClientes, parseFiltros, resumir } from "@/lib/data";

export async function GET(req: Request) {
  const sp = Object.fromEntries(new URL(req.url).searchParams);
  return Response.json(resumir(filtrarClientes(parseFiltros(sp))));
}

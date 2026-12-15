import { basePiloto, EM_ALERTA, filtrarClientes, mapaDores, parseFiltros, resumir, resumoMobilizacao } from "@/lib/data";

export async function GET(req: Request) {
  const sp = Object.fromEntries(new URL(req.url).searchParams);
  const clientes = filtrarClientes(parseFiltros(sp));
  return Response.json({
    ...resumir(clientes),
    atendimentoProativo: clientes.filter((c) => c.atendimento_proativo).length,
    mobilizacao: resumoMobilizacao(clientes),
    pilotoBase: basePiloto(clientes),
    mapaDores: mapaDores(clientes.filter((c) => EM_ALERTA.includes(c.faixa))),
  });
}

import { ArrowDown, ArrowRight, Boxes, Braces, Cpu, Database, FileJson, Lock, MonitorSmartphone, RadioTower, Receipt, Send, TicketCheck } from "lucide-react";
import type { ReactNode } from "react";

import { ClientePicker } from "@/components/ClientePicker";
import { CopyButton } from "@/components/CopyButton";
import { Card, FaixaBadge, PageHeader } from "@/components/ui";
import { WhatIf, type CarteiraItem } from "@/components/WhatIf";
import { getCliente, getSnapshot } from "@/lib/data";
import { brl, FAIXA_ROTULO, int, num, pct, scoreTxt } from "@/lib/format";
import { FAIXAS } from "@/lib/types";

export default async function Arquitetura({ searchParams }: PageProps<"/arquitetura">) {
  const sp = await searchParams;
  const snap = getSnapshot();
  const elegiveis = snap.clientes.filter((c) => c.faixa !== "VERDE");
  const pedido = Number(Array.isArray(sp.cliente) ? sp.cliente[0] : sp.cliente);
  const c = (Number.isFinite(pedido) && getCliente(pedido)) || elegiveis[0];
  const payload = c.integracao_simulada ?? null;
  const json = payload ? JSON.stringify(payload, null, 2) : "";

  const opcoes = [
    ...elegiveis.map((x) => ({ id: x.id, label: `${scoreTxt(x.score)} · ${FAIXA_ROTULO[x.faixa]} · ${x.nome}` })),
    ...(c.faixa === "VERDE" ? [{ id: c.id, label: `${scoreTxt(c.score)} · Verde · ${c.nome}` }] : []),
  ];

  const carteira: CarteiraItem[] = snap.clientes.map((x) => ({
    v: x.valor_mensal,
    f: Object.fromEntries(Object.entries(x.cenarios).map(([k, v]) => [k, FAIXAS.indexOf(v.faixa)])),
  }));
  const { meta } = snap;
  const mc = meta.modelo.cliente;
  const mp = meta.modelo.ponto;

  return (
    <>
      <PageHeader title="Arquitetura & Integração Futura" subtitle="Como os dados fluem hoje (offline) e como o diagnóstico chegará ao Bitrix24">
        <ClientePicker atual={c.id} opcoes={opcoes} />
      </PageHeader>

      <Card title="Fluxo de dados" subtitle="Nesta fase nenhuma API externa é chamada: as fontes são planilhas fictícias em data/raw (LGPD)">
        <div className="grid items-stretch gap-3 lg:grid-cols-[1fr_auto_1.3fr_auto_1fr_auto_1fr]">
          <Coluna titulo="Fontes (data/raw/*.xlsx)">
            <Bloco icon={<RadioTower size={14} />} cor="var(--cat-1)" titulo="Zabbix" texto="eventos · eventid ↔ r_eventid · tag → Etiqueta" />
            <Bloco icon={<TicketCheck size={14} />} cor="var(--cat-3)" titulo="Bitrix24" texto="empresas · pontos · chamados · faturamento · cancelamentos" />
            <Bloco icon={<Receipt size={14} />} cor="var(--cat-2)" titulo="Omie" texto="clientes (CNPJ) · contas a receber (NFCom)" />
          </Coluna>
          <Seta />
          <Coluna titulo="Pipeline Python (uv)">
            <Bloco icon={<Database size={14} />} titulo="auditoria_dados.py" texto="joins, datas → America/Fortaleza, pareamento Zabbix, corte 31/08/2026" />
            <Bloco icon={<Boxes size={14} />} titulo="Features 30/60/90d" texto="ponto e cliente, estado reconstruído em cada snapshot mensal (sem vazamento)" />
            <Bloco
              icon={<Cpu size={14} />}
              titulo="Modelos scikit-learn"
              texto={`cliente: ${mc.modelo} · ponto: ${mp.modelo} · validação temporal (AUC ${num(meta.modelo.agregado_holdout.roc_auc, 2)})`}
            />
            <Bloco icon={<Braces size={14} />} titulo="Perfis + playbook" texto="contribuição por fonte → Técnico / Financeiro / Relacionamento / Misto; ações com dono e prazo" />
          </Coluna>
          <Seta />
          <Coluna titulo="Artefatos">
            <Bloco icon={<FileJson size={14} />} titulo="risk_snapshot.json" texto={`${int(snap.clientes.length)} clientes · score, evidências, cenários, payload`} />
            <Bloco icon={<FileJson size={14} />} titulo="risk_timeline.json" texto="eventos dos últimos 90 dias por cliente" />
          </Coluna>
          <Seta />
          <Coluna titulo="Consumo">
            <Bloco icon={<MonitorSmartphone size={14} />} titulo="Next.js (servidor)" texto="Server Components + /api/*: só recortes chegam ao navegador" />
            <Bloco icon={<Send size={14} />} cor="var(--cat-3)" titulo="Bitrix24 (futuro)" texto="crm.item.add + tasks.task.add — hoje apenas simulado" tracejado />
          </Coluna>
        </div>
        <div className="mt-4 grid gap-2 text-xs text-ink-2 md:grid-cols-2">
          <div className="rounded-lg bg-surface-2 p-3">
            <div className="mb-1 font-medium text-ink">API (somente leitura, servidor)</div>
            <code className="block">GET /api/resumo?empresa=&amp;segmento=&amp;perfil=</code>
            <code className="block">GET /api/clientes?ordem=score|valor&amp;faixa=&amp;pagina=</code>
            <code className="block">GET /api/clientes/{"{id}"}</code>
            <code className="block">GET /api/clientes/{"{id}"}/timeline</code>
            <code className="block">GET /api/clientes/{"{id}"}/bitrix-payload</code>
          </div>
          <div className="flex gap-2 rounded-lg bg-surface-2 p-3">
            <Lock size={14} className="mt-0.5 shrink-0" />
            <span>
              Próxima fase: trocar a leitura das planilhas por conectores (Zabbix API, Bitrix24 REST, Omie API), agendar o pipeline e enviar os payloads abaixo
              via webhook de entrada do Bitrix24 — sem alterar o contrato do JSON consumido pelo app.
            </span>
          </div>
        </div>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-2">
        <Card
          title="Payload simulado para o Bitrix24"
          subtitle={
            <span className="inline-flex flex-wrap items-center gap-2">
              {c.nome} <FaixaBadge faixa={c.faixa} score={c.score} /> · campos <code>[Sugerido]</code> destacados
            </span>
          }
          action={payload ? <CopyButton texto={json} /> : undefined}
        >
          {payload ? (
            <JsonView json={json} />
          ) : (
            <p className="text-sm text-ink-2">Cliente Verde: nenhum card é criado no Bitrix24 (apenas monitoramento). Escolha um cliente Amarelo ou Vermelho.</p>
          )}
        </Card>

        <Card title="Simulador “E se?”" subtitle="Risco recalculado pelos modelos treinados (cenários pré-computados no pipeline)">
          <WhatIf
            nome={c.nome}
            cenarios={c.cenarios}
            rotulos={meta.cenarios as Record<"i" | "b" | "c", string>}
            aplicavel={{ i: c.incidentes_abertos.length > 0, b: c.financeiro.titulos_atrasados > 0, c: c.chamados_abertos > 0 }}
            detalhes={{
              i: c.incidentes_abertos.length
                ? `${c.incidentes_abertos.length} incidente(s) Zabbix com r_eventid = 0 no corte`
                : "sem incidente aberto no corte",
              b: c.financeiro.titulos_atrasados
                ? `${c.financeiro.titulos_atrasados} título(s) em atraso · ${brl(c.financeiro.valor_atrasado)}`
                : "sem títulos em atraso no corte",
              c: c.chamados_abertos ? `${c.chamados_abertos} chamado(s) aberto(s), ${c.chamados_abertos_fora_prazo} fora do prazo` : "sem chamados abertos no corte",
            }}
            carteira={carteira}
          />
          <p className="mt-4 text-xs text-ink-2">
            O cenário zera apenas o estado no corte (incidente aberto, boleto vencido, chamado aberto); as falhas já ocorridas continuam nas janelas de
            30/60/90 dias. Taxa base de pedido em 90 dias: {pct(meta.taxa_base_cliente_90d)}.
          </p>
        </Card>
      </div>
    </>
  );
}

function Coluna({ titulo, children }: { titulo: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-2">
      <div className="text-xs font-medium text-ink-2">{titulo}</div>
      {children}
    </div>
  );
}

function Bloco({ icon, titulo, texto, cor, tracejado }: { icon: ReactNode; titulo: string; texto: string; cor?: string; tracejado?: boolean }) {
  return (
    <div
      className={`rounded-lg border bg-surface p-2.5 ${tracejado ? "border-dashed border-ink-2/50" : "border-border"}`}
      style={cor ? { boxShadow: `inset 3px 0 0 ${cor}` } : undefined}
    >
      <div className="flex items-center gap-1.5 text-sm font-medium">
        <span style={{ color: cor ?? "var(--ink-2)" }}>{icon}</span>
        {titulo}
      </div>
      <div className="mt-0.5 text-xs text-ink-2">{texto}</div>
    </div>
  );
}

function Seta() {
  return (
    <div className="flex items-center justify-center text-ink-2" aria-hidden>
      <ArrowRight size={18} className="hidden lg:block" />
      <ArrowDown size={18} className="lg:hidden" />
    </div>
  );
}

/** JSON indentado com as chaves "[Sugerido] …" em destaque. Renderizado no servidor. */
function JsonView({ json }: { json: string }) {
  return (
    <pre className="max-h-[560px] overflow-auto rounded-lg bg-surface-2 p-3 text-[11px] leading-relaxed">
      {json.split("\n").map((linha, i) => {
        const m = linha.match(/^(\s*)("(?:[^"\\]|\\.)*")(:\s?)(.*)$/);
        if (!m) return <div key={i}>{linha}</div>;
        const sugerido = m[2].startsWith('"[Sugerido]');
        return (
          <div key={i} className={sugerido ? "-mx-3 px-3" : ""} style={sugerido ? { background: "color-mix(in oklab, var(--cat-4) 12%, transparent)" } : undefined}>
            {m[1]}
            <span className={sugerido ? "font-semibold" : "text-ink-2"} style={sugerido ? { color: "var(--cat-4)" } : undefined}>
              {m[2]}
            </span>
            {m[3]}
            <span>{m[4]}</span>
          </div>
        );
      })}
    </pre>
  );
}

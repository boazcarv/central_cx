import {
  ArrowDown,
  ArrowRight,
  BellRing,
  Boxes,
  Braces,
  Cpu,
  Database,
  FileJson,
  Lock,
  Mail,
  MessageCircle,
  MessageSquareText,
  MonitorSmartphone,
  Radar,
  RadioTower,
  Receipt,
  Send,
  TicketCheck,
} from "lucide-react";
import type { ReactNode } from "react";

import { ClienteLink } from "@/components/ClienteLink";
import { ClientePicker } from "@/components/ClientePicker";
import { DisparoAlerta } from "@/components/motion/DisparoAlerta";
import { CopyButton } from "@/components/CopyButton";
import { Card, DonoTag, FaixaBadge, PageHeader } from "@/components/ui";
import { WhatIf, type CarteiraItem } from "@/components/WhatIf";
import { getCliente, getSnapshot } from "@/lib/data";
import { brl, dataHora, FAIXA_ROTULO, int, num, pct, scoreTxt } from "@/lib/format";
import { FAIXAS, SETORES } from "@/lib/types";

type Chamada = { metodo: string; payload: Record<string, unknown> };
type Payload = { chamadas: Chamada[]; comunicacao_cliente: { metodo: string; canal: string; status: string }[] };

export default async function Arquitetura({ searchParams }: PageProps<"/admin/arquitetura">) {
  const sp = await searchParams;
  const snap = getSnapshot();
  const elegiveis = snap.clientes.filter((c) => c.integracao_simulada);
  const pedido = Number(Array.isArray(sp.cliente) ? sp.cliente[0] : sp.cliente);
  const c = (Number.isFinite(pedido) && getCliente(pedido)) || elegiveis[0];
  const payload = c.integracao_simulada ?? null;
  const json = payload ? JSON.stringify(payload, null, 2) : "";

  const opcoes = [
    ...elegiveis.map((x) => ({
      id: x.id,
      label: `${scoreTxt(x.score)} · ${FAIXA_ROTULO[x.faixa]}${x.mobilizacao?.tipo === "preventivo" ? " (proativo)" : ""} · ${x.nome}`,
    })),
    ...(!c.integracao_simulada ? [{ id: c.id, label: `${scoreTxt(c.score)} · Verde · ${c.nome}` }] : []),
  ];

  const carteira: CarteiraItem[] = snap.clientes.map((x) => ({
    v: x.valor_mensal,
    f: Object.fromEntries(Object.entries(x.cenarios).map(([k, v]) => [k, FAIXAS.indexOf(v.faixa)])),
  }));
  const { meta } = snap;
  const p = payload as Payload | null;
  const sequencia = p
    ? Object.entries(
        p.chamadas.reduce<Record<string, number>>((acc, ch) => ({ ...acc, [ch.metodo]: (acc[ch.metodo] ?? 0) + 1 }), {}),
      )
    : [];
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
            <Bloco
              icon={<Braces size={14} />}
              titulo="Perfis + playbook"
              texto="contribuição por fonte → Técnico / Financeiro / Relacionamento / Misto; ações com dono (NOC, Comercial, Projetos, Financeiro) e prazo"
            />
            <Bloco
              icon={<Radar size={14} />}
              titulo="Radar proativo"
              texto={`alarmes Zabbix + chamados no mesmo ponto em ${meta.radar_proativo.janela_dias} dias → atendimento_proativo`}
            />
          </Coluna>
          <Seta />
          <Coluna titulo="Artefatos">
            <Bloco icon={<FileJson size={14} />} titulo="risk_snapshot.json" texto={`${int(snap.clientes.length)} clientes · score, evidências, cenários, payload`} />
            <Bloco icon={<FileJson size={14} />} titulo="risk_timeline.json" texto="eventos dos últimos 90 dias por cliente" />
          </Coluna>
          <Seta />
          <Coluna titulo="Consumo">
            <Bloco icon={<MonitorSmartphone size={14} />} titulo="Next.js (servidor)" texto="Server Components + /api/*: só recortes chegam ao navegador" />
            <Bloco
              icon={<Send size={14} />}
              cor="var(--cat-3)"
              titulo="Bitrix24 (futuro)"
              texto="card + triagem 24h + notificação dos 4 setores + tarefas + WhatsApp/SMS/E-mail; hoje apenas simulado"
              tracejado
            />
          </Coluna>
        </div>
        <div className="mt-4 grid gap-2 text-xs text-ink-2 md:grid-cols-2">
          <div className="rounded-lg bg-surface-2 p-3">
            <div className="mb-1 font-medium text-ink">API (somente leitura, servidor)</div>
            <code className="block">GET /api/resumo?empresa=&amp;segmento=&amp;perfil= (KPIs, piloto, mobilização, mapa de dores)</code>
            <code className="block">GET /api/clientes?ordem=score|valor&amp;faixa=&amp;lider=&amp;proativo=1&amp;pagina=</code>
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
          title={
            <span className="flex items-center gap-2">
              <BellRing size={16} aria-hidden /> Mobilização multi-setor (100% Bitrix24)
            </span>
          }
          subtitle={`Todo cliente Amarelo, Vermelho ou Crítico notifica os 4 setores ao mesmo tempo; um setor lidera a triagem em ${meta.sla_triagem_horas}h`}
        >
          <ol className="space-y-2 text-xs">
            {[
              ["crm.item.add", "Card de risco no funil de retenção com os campos [Sugerido] (score, perfil, setor líder, prazo de triagem)."],
              ["tasks.task.add", `Tarefa de triagem com prazo de ${meta.sla_triagem_horas}h: responsável = setor líder, co-executores = demais setores.`],
              ["im.notify.system.add × 4", "Notificação para NOC, Comercial, Projetos e Financeiro com o papel de cada um no caso."],
              ["tasks.task.add × N", "Uma tarefa por ação do playbook, com dono e prazo."],
              ["Canais abertos / atividades", "Rascunhos de WhatsApp, SMS e e-mail para aprovação do Comercial."],
            ].map(([m, t], i) => (
              <li key={m} className="flex gap-3">
                <span className="tabular flex size-5 shrink-0 items-center justify-center rounded-full bg-surface-2 text-[11px] font-medium">{i + 1}</span>
                <span>
                  <code className="font-medium">{m}</code> <span className="text-ink-2">— {t}</span>
                </span>
              </li>
            ))}
          </ol>
          <table className="mt-4 w-full text-xs">
            <thead className="text-ink-2">
              <tr>
                <th className="py-1 text-left font-normal">Setor</th>
                <th className="py-1 text-left font-normal">Papel</th>
                <th className="py-1 text-left font-normal">Lidera quando</th>
              </tr>
            </thead>
            <tbody>
              {meta.setores.map(({ setor, papel }) => (
                <tr key={setor} className="border-t border-line align-top">
                  <td className="py-1.5 pr-2">
                    <DonoTag dono={setor} />
                  </td>
                  <td className="py-1.5 pr-2 text-ink-2">{papel}</td>
                  <td className="py-1.5 text-ink-2">{LIDERA[setor]}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="mt-3 text-xs text-ink-2">
            Clientes Verdes marcados pelo radar proativo recebem alerta preventivo só para NOC e Comercial, com a mesma triagem de {meta.sla_triagem_horas}h.
          </p>
          <div className="mt-4 border-t border-line pt-4">
            <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
              <span className="font-medium">Simular para {c.nome}</span>
              <FaixaBadge faixa={c.faixa} score={c.score} />
            </div>
            {c.mobilizacao ? (
              <DisparoAlerta
                key={c.id}
                prazo={dataHora(c.mobilizacao.prazo_triagem)}
                setores={SETORES.map((s) => ({
                  setor: s,
                  papel: c.mobilizacao?.papeis[s],
                  notificado: !!c.mobilizacao?.setores_notificados.includes(s),
                  lider: s === c.mobilizacao?.setor_lider,
                }))}
              />
            ) : (
              <p className="text-xs text-ink-2">Cliente Verde fora do radar: nenhum alerta é disparado.</p>
            )}
          </div>
        </Card>

        <Card title="Canais integrados do Bitrix24" subtitle="Comunicação proativa com o cliente, disparada a partir do card de risco">
          <div className="grid gap-3">
            {[
              {
                icon: <MessageCircle size={14} />,
                titulo: "WhatsApp: API Oficial (Meta)",
                texto: "Conector do WhatsApp Business no Canal Aberto do Bitrix24; mensagem vinculada ao card (imopenlines.crm.message.add).",
              },
              {
                icon: <MessageSquareText size={14} />,
                titulo: "SMS (API)",
                texto: "Provedor de SMS registrado no Bitrix24 (messageservice); texto curto com o status do NOC e o prazo do Comercial.",
              },
              {
                icon: <Mail size={14} />,
                titulo: "E-mail (Google Workspace)",
                texto: "Caixa do Google Workspace conectada ao CRM; e-mail registrado como atividade do card (crm.activity.add, tipo e-mail).",
              },
            ].map((b) => (
              <Bloco key={b.titulo} icon={b.icon} cor="var(--cat-3)" titulo={b.titulo} texto={b.texto} tracejado />
            ))}
          </div>
          <p className="mt-3 text-xs text-ink-2">
            As mensagens são geradas no pipeline com o ponto afetado e o status do NOC e do Comercial; contatos ficam como variáveis do CRM
            (<code>{"{{contato_principal}}"}</code>, <code>{"{{telefone_whatsapp}}"}</code>, <code>{"{{email_contato}}"}</code>). Nenhum envio é feito nesta
            fase. Veja as mensagens de cada cliente no Raio-X.
          </p>
          {c.comunicacao && (
            <ClienteLink href={`/admin/clientes/${c.id}`} className="mt-2 inline-block text-xs text-accent hover:underline">
              Abrir mensagens de {c.nome} no Raio-X
            </ClienteLink>
          )}
        </Card>
      </div>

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
            <>
              {c.mobilizacao && (
                <div className="mb-3 flex flex-wrap items-center gap-2 text-xs">
                  <span className="text-ink-2">Líder:</span> <DonoTag dono={c.mobilizacao.setor_lider} />
                  <span className="text-ink-2">· notifica {c.mobilizacao.setores_notificados.join(", ")} · triagem até {dataHora(c.mobilizacao.prazo_triagem)}</span>
                </div>
              )}
              <div className="mb-3 flex flex-wrap gap-1.5 text-[11px]">
                {sequencia.map(([m, n]) => (
                  <span key={m} className="rounded-md bg-surface-2 px-1.5 py-0.5">
                    <code>{m}</code> × {n}
                  </span>
                ))}
                {p && p.comunicacao_cliente.length > 0 && (
                  <span className="rounded-md bg-surface-2 px-1.5 py-0.5">{p.comunicacao_cliente.length} rascunhos de comunicação</span>
                )}
              </div>
              <JsonView json={json} />
            </>
          ) : (
            <p className="text-sm text-ink-2">
              Cliente Verde fora do radar proativo: nenhum card é criado no Bitrix24 (apenas monitoramento). Escolha um cliente Amarelo, Vermelho ou com atendimento
              proativo.
            </p>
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

const LIDERA: Record<string, string> = {
  NOC: "Técnico agudo (incidente ativo ou radar proativo)",
  Comercial: "Relacionamento; Misto com relacionamento como maior peso",
  Projetos: "Técnico crônico (recorrência em 90 dias)",
  Financeiro: "Financeiro (atraso ou quebra de pontualidade)",
};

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

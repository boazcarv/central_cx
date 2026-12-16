"use client";

import { LayoutGroup, motion } from "framer-motion";
import { Mail, MessageCircle, MessageSquareText } from "lucide-react";
import { useState } from "react";

import type { CanalComunicacao, Comunicacao } from "@/lib/types";

import { CopyButton } from "./CopyButton";
import { TRANSICAO } from "./motion/tokens";

const ICONE = { WhatsApp: MessageCircle, SMS: MessageSquareText, "E-mail": Mail } as const;
const ROTULO = { WhatsApp: "WhatsApp Meta", SMS: "SMS", "E-mail": "E-mail Google Workspace" } as const;

/** Segmentos de SMS: GSM-7 (160/153) ou UCS-2 (70/67) se houver acentos. */
function segmentosSms(t: string) {
  const gsm = /^[\x20-\x7E\n\r]*$/.test(t);
  const [um, varios] = gsm ? [160, 153] : [70, 67];
  return { n: t.length <= um ? 1 : Math.ceil(t.length / varios), gsm };
}

/** Realça as variáveis do CRM ({{...}}) que o Bitrix24 preenche no envio. */
function Mensagem({ texto }: { texto: string }) {
  const partes = texto.split(/(\{\{[^}]+\}\})/g);
  return (
    <p className="text-sm leading-relaxed whitespace-pre-wrap">
      {partes.map((p, i) =>
        p.startsWith("{{") ? (
          <code key={i} className="rounded bg-accent/10 px-1 text-[12px] text-accent">
            {p}
          </code>
        ) : (
          <span key={i}>{p}</span>
        ),
      )}
    </p>
  );
}

export function ComunicacaoProativa({ com }: { com: Comunicacao }) {
  const [ativo, setAtivo] = useState<CanalComunicacao["canal"]>("WhatsApp");
  const canal = com.canais.find((c) => c.canal === ativo) ?? com.canais[0];
  const sms = canal.canal === "SMS" ? segmentosSms(canal.mensagem) : null;
  const textoCopia = canal.assunto ? `Assunto: ${canal.assunto}\n\n${canal.mensagem}` : canal.mensagem;

  return (
    <div>
      <dl className="mb-4 grid gap-2 text-xs sm:grid-cols-3">
        <div className="rounded-lg bg-surface-2 p-2.5">
          <dt className="text-ink-2">Ponto afetado</dt>
          <dd className="mt-0.5 font-medium">{com.ponto_afetado ?? "Conta (sem ponto específico)"}</dd>
        </div>
        <div className="rounded-lg bg-surface-2 p-2.5">
          <dt className="text-ink-2">Status NOC</dt>
          <dd className="mt-0.5 font-medium first-letter:uppercase">{com.status_noc}</dd>
        </div>
        <div className="rounded-lg bg-surface-2 p-2.5">
          <dt className="text-ink-2">Status Comercial</dt>
          <dd className="mt-0.5 font-medium first-letter:uppercase">{com.status_comercial}</dd>
        </div>
      </dl>

      <LayoutGroup id="canais">
        <div role="tablist" aria-label="Canal" className="mb-3 inline-flex flex-wrap rounded-lg bg-surface-2 p-0.5 text-xs">
          {com.canais.map((c) => {
            const Icon = ICONE[c.canal];
            const sel = ativo === c.canal;
            return (
              <button
                key={c.canal}
                role="tab"
                type="button"
                aria-selected={sel}
                onClick={() => setAtivo(c.canal)}
                className={`relative inline-flex items-center gap-1.5 rounded-md px-3 py-1 ${sel ? "font-medium text-ink" : "text-ink-2 hover:text-ink"}`}
              >
                {sel && <motion.span layoutId="canal-ativo" transition={TRANSICAO} className="absolute inset-0 rounded-md bg-surface shadow-sm" aria-hidden />}
                <Icon size={13} aria-hidden className="relative" />
                <span className="relative">{ROTULO[c.canal]}</span>
              </button>
            );
          })}
        </div>
      </LayoutGroup>

      <div role="tabpanel" className="rounded-lg border border-border">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-line px-3 py-2 text-xs text-ink-2">
          <span>
            Para <code className="text-accent">{canal.destino}</code> · {canal.provedor}
          </span>
          <CopyButton texto={textoCopia} rotulo="Copiar mensagem" />
        </div>
        <motion.div key={canal.canal} className="p-3" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: 0.15, ease: "easeOut" }}>
          {canal.assunto && (
            <div className="mb-2 text-sm">
              <span className="text-ink-2">Assunto:</span> <span className="font-medium">{canal.assunto}</span>
            </div>
          )}
          <Mensagem texto={canal.mensagem} />
        </motion.div>
        <div className="flex flex-wrap justify-between gap-2 border-t border-line px-3 py-2 text-[11px] text-ink-2">
          <span>
            Método sugerido: <code>{canal.metodo_sugerido}</code>
          </span>
          <span className="tabular">
            {canal.mensagem.length} caracteres
            {sms && ` · ${sms.n} SMS (${sms.gsm ? "GSM-7" : "com acentos: UCS-2"})`}
          </span>
        </div>
      </div>
      <p className="mt-2 text-xs text-ink-2">
        Rascunho gerado a partir do diagnóstico. O envio pelo Bitrix24 depende da aprovação do Comercial; nesta fase nenhuma mensagem é enviada
        (dados fictícios, LGPD). As variáveis entre chaves são preenchidas pelo CRM.
      </p>
    </div>
  );
}

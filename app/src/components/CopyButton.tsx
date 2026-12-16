"use client";

import { Check, Copy } from "lucide-react";
import { useState } from "react";

export function CopyButton({ texto, rotulo = "Copiar JSON" }: { texto: string; rotulo?: string }) {
  const [ok, setOk] = useState(false);
  return (
    <button
      type="button"
      onClick={async () => {
        await navigator.clipboard.writeText(texto);
        setOk(true);
        setTimeout(() => setOk(false), 1500);
      }}
      className="inline-flex h-7 shrink-0 items-center whitespace-nowrap gap-1 rounded-md border border-border bg-surface px-2 text-xs hover:bg-surface-2"
    >
      {ok ? <Check size={12} /> : <Copy size={12} />} {ok ? "Copiado" : rotulo}
    </button>
  );
}

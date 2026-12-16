"use client";

import { useRouter } from "next/navigation";
import { useTransition } from "react";

export function ClientePicker({ atual, opcoes }: { atual: number; opcoes: { id: number; label: string }[] }) {
  const router = useRouter();
  const [pending, start] = useTransition();
  return (
    <select
      value={atual}
      aria-label="Cliente"
      onChange={(e) => start(() => router.push(`/admin/arquitetura?cliente=${e.target.value}`, { scroll: false }))}
      className={`h-8 max-w-[360px] rounded-lg border border-border bg-surface px-2 text-sm outline-none focus:ring-2 focus:ring-accent/40 ${pending ? "opacity-60" : ""}`}
    >
      {opcoes.map((o) => (
        <option key={o.id} value={o.id}>
          {o.label}
        </option>
      ))}
    </select>
  );
}

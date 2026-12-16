import type { Metadata } from "next";
import type { ReactNode } from "react";

import { MotionProviders } from "@/components/motion/Providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "Central de Experiência do Cliente — Grupo Interjato",
  description: "Antecipação de pedidos de cancelamento cruzando Zabbix, Bitrix24 e Omie",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="pt-BR">
      <body className="min-h-screen font-sans antialiased">
        <MotionProviders>
          {children}
        </MotionProviders>
      </body>
    </html>
  );
}

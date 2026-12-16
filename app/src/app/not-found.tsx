import Link from "next/link";

export default function NotFound() {
  return (
    <div className="py-20 text-center">
      <h1 className="text-lg font-semibold">Não encontrado</h1>
      <p className="mt-1 text-sm text-ink-2">O cliente ou a página solicitada não existe neste snapshot.</p>
      <Link href="/admin/fila" className="mt-4 inline-block text-sm text-accent hover:underline">
        Voltar para a fila
      </Link>
    </div>
  );
}

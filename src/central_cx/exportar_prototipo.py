"""Exporta os resultados do banco para o protótipo navegável (prototipo/dados.json).

Uso:  python -m central_cx.exportar_prototipo
Depois: python -m http.server -d prototipo  e abra http://localhost:8000
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from . import armazenamento
from .config import caminho_banco, carregar, raiz

SEMANAS = 26


def _q(sql: str) -> pd.DataFrame:
    return armazenamento.consultar(caminho_banco(), sql)


def exportar(destino: Path | None = None) -> Path:
    destino = destino or raiz() / "prototipo" / "dados.json"
    meta = armazenamento.documento(caminho_banco(), "metadados")
    metricas = armazenamento.documento(caminho_banco(), "metricas")
    t = pd.Timestamp(meta["data_ref"])
    ini = t - pd.Timedelta(weeks=SEMANAS)
    semanas = pd.date_range(ini, t, freq="W-MON")[-SEMANAS:]

    cli = _q("SELECT * FROM clientes").set_index("cliente_id")
    notas = _q("SELECT * FROM notas_atuais").sort_values("nota", ascending=False)
    pontos = _q("SELECT cliente_id, count(*) n FROM pontos GROUP BY 1").set_index("cliente_id")["n"]
    evol = _q("SELECT cliente_id, data_ref, nota FROM evolucao_notas ORDER BY data_ref")
    datas_evol = sorted(evol["data_ref"].unique())
    q = _q(f"SELECT cliente_id, inicio, fim, tipo, descricao FROM quedas WHERE inicio >= '{ini}'")
    ch = _q(f"SELECT cliente_id, aberto_em, categoria, reaberto FROM chamados WHERE aberto_em >= '{ini}'")
    pg = _q(f"SELECT cliente_id, vencimento, pago_em, valor FROM pagamentos WHERE vencimento >= '{ini}' "
            f"AND vencimento < '{t}'")

    q["semana"] = q["inicio"].dt.to_period("W-SUN").dt.start_time
    q["min"] = ((q["fim"].fillna(t) - q["inicio"]).dt.total_seconds() / 60).clip(lower=0)
    ch["semana"] = ch["aberto_em"].dt.to_period("W-SUN").dt.start_time
    pg["atraso"] = ((pg["pago_em"].fillna(t) - pg["vencimento"]).dt.days).clip(lower=0)

    def serie(df: pd.DataFrame, cid: int, filtro=None, col: str | None = None) -> list[int]:
        d = df[df["cliente_id"] == cid]
        if filtro is not None:
            d = d[filtro(d)]
        s = d.groupby("semana")[col].sum() if col else d.groupby("semana").size()
        return [int(round(v)) for v in s.reindex(semanas).fillna(0)]

    playbooks: list[dict] = []
    chave_pb: dict[str, int] = {}
    clientes = []
    for n in notas.itertuples():
        cid = int(n.cliente_id)
        c = cli.loc[cid]
        pb_key = n.acao
        if pb_key not in chave_pb:
            chave_pb[pb_key] = len(playbooks)
            playbooks.append({"acao": n.acao, "resp": n.responsavel, "prazo": int(n.prazo_horas),
                              "passos": json.loads(n.passos)})
        fatores = json.loads(n.fatores)
        qc, cc, pc = q[q["cliente_id"] == cid], ch[ch["cliente_id"] == cid], pg[pg["cliente_id"] == cid]
        eventos = (
            [(r.inicio, "Zabbix", f"{r.tipo}: {r.descricao} ({int(r.min)} min)") for r in qc.itertuples()]
            + [(r.aberto_em, "Bitrix24", f"Chamado: {r.categoria}" + (" (reaberto)" if r.reaberto else ""))
               for r in cc.itertuples()]
            + [(r.vencimento, "Omie", f"Fatura {'paga' if pd.notna(r.pago_em) else 'em aberto'} "
                                      f"com {int(r.atraso)} dias de atraso") for r in pc.itertuples() if r.atraso > 5]
        )
        eventos = sorted(eventos, key=lambda e: e[0], reverse=True)[:8]
        ev = evol[evol["cliente_id"] == cid].set_index("data_ref")["nota"].reindex(datas_evol)
        clientes.append({
            "id": cid, "nome": c["nome"], "emp": c["empresa_grupo"], "tipo": c["tipo"], "cidade": c["cidade"],
            "mens": round(float(c["mensalidade"]), 2), "pts": int(pontos.get(cid, 0)),
            "desde": pd.Timestamp(c["inicio_contrato"]).strftime("%m/%Y"),
            "nota": n.nota, "nr": n.nota_regras, "nm": n.nota_modelo, "faixa": n.faixa, "motivo": n.motivo_principal,
            "cat": json.loads(n.pontos_por_categoria),
            "fat": [[f["pontos"], f["categoria"], f["texto"]] for f in fatores],
            "prot": [p["texto"] for p in json.loads(n.protecoes)],
            "pb": chave_pb[pb_key], "ref": json.loads(n.reforcos),
            "ev": [None if pd.isna(v) else round(float(v), 1) for v in ev],
            "sq": serie(q, cid, lambda d: d["tipo"] == "Queda"),
            "si": serie(q, cid, lambda d: d["tipo"] != "Queda"),
            "sc": serie(ch, cid),
            "sm": serie(q, cid, lambda d: d["tipo"] == "Queda", "min"),
            "pg": [[r.vencimento.strftime("%d/%m/%Y"), int(r.atraso), "Paga" if pd.notna(r.pago_em) else "Em aberto"]
                   for r in pc.sort_values("vencimento").tail(6).itertuples()],
            "eventos": [[e[0].strftime("%d/%m %H:%M"), e[1], e[2]] for e in eventos],
        })

    pacote = {
        "meta": {**meta, "datas_evolucao": [pd.Timestamp(d).strftime("%m/%Y") for d in datas_evol],
                 "semanas": [s.strftime("%d/%m") for s in semanas]},
        "metricas": metricas, "playbooks": playbooks,
        "regras": _q("SELECT feature, categoria, peso, inicio, fim FROM regras_calibradas").to_dict("records"),
        "fontes": carregar("fontes").get("modo", "csv"),
    }
    destino.parent.mkdir(parents=True, exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        f.write("{\n" + ",\n".join(f'"{k}": {json.dumps(v, ensure_ascii=False, default=str)}'
                                   for k, v in pacote.items()))
        f.write(',\n"clientes": [\n' + ",\n".join(json.dumps(c, ensure_ascii=False) for c in clientes) + "\n]}\n")
    return destino


if __name__ == "__main__":
    caminho = exportar()
    print(f"{caminho} ({caminho.stat().st_size / 1024:.0f} KB)")

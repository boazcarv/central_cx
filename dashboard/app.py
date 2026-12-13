"""Painel da Central Inteligente de Experiência do Cliente.

Uso:  streamlit run dashboard/app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import dados  # noqa: E402

st.set_page_config(page_title="Central de Experiência do Cliente", page_icon="📡", layout="wide")

COR_FAIXA = {"Alto": "#C2410C", "Médio": "#D97706", "Baixo": "#64748B"}
COR_MOTIVO = {"Técnico": "#2563EB", "Atendimento": "#7C3AED", "Financeiro": "#0F766E", "Relacionamento": "#B45309"}


def brl(v: float) -> str:
    return "R$ " + f"{v:,.0f}".replace(",", ".")


def chip(texto: str, cor: str) -> str:
    return (f"<span style='background:{cor}1A;color:{cor};border:1px solid {cor}55;border-radius:999px;"
            f"padding:2px 10px;font-size:0.85rem;font-weight:600'>{texto}</span>")


@st.cache_data(ttl=60)
def carregar_lista() -> pd.DataFrame:
    return pd.DataFrame(dados.listar_clientes())


# ---------------- Navegação ----------------
if "cliente" not in st.session_state:
    st.session_state.cliente = None
if "ir_para" in st.session_state:  # navegação pedida por um clique na tabela
    st.session_state.pagina = st.session_state.pop("ir_para")
pagina = st.sidebar.radio("Navegação", ["Clientes em risco", "Ficha do cliente", "Como a nota funciona"],
                          key="pagina")
meta = dados.metadados()
st.sidebar.caption(f"Dados até {pd.Timestamp(meta['data_ref']).strftime('%d/%m/%Y')} · fonte: {meta['fonte'].upper()}"
                   f" · base fictícia (LGPD)")


def abrir_cliente(cid: int) -> None:
    st.session_state.cliente = int(cid)
    st.session_state.ir_para = "Ficha do cliente"


# ---------------- Página 1: clientes em risco ----------------
def pagina_lista() -> None:
    st.title("Clientes em risco de cancelamento")
    r = dados.resumo()
    st.caption("A nota (0 a 100) estima o risco de o cliente pedir cancelamento nos próximos "
               f"{meta['horizonte_dias']} dias, cruzando quedas (Zabbix), chamados (Bitrix24) e pagamentos (Omie).")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Clientes ativos", r["clientes_ativos"])
    c2.metric("Risco alto", r["por_faixa"]["Alto"], help=f"Nota ≥ {meta['faixas']['Alto']}")
    c3.metric("Receita mensal em risco alto", brl(r["receita_mensal_em_risco"]["Alto"]))
    c4.metric("Risco médio", r["por_faixa"]["Médio"], help=f"Nota entre {meta['faixas']['Médio']} e {meta['faixas']['Alto']}")

    lista = carregar_lista()
    with st.sidebar:
        st.subheader("Filtros")
        faixas = st.multiselect("Faixa", ["Alto", "Médio", "Baixo"], default=["Alto", "Médio"])
        motivos = st.multiselect("Motivo", list(COR_MOTIVO), placeholder="Todos")
        empresas = st.multiselect("Empresa do grupo", sorted(lista["empresa_grupo"].unique()), placeholder="Todas")
        tipo = st.radio("Tipo de cliente", ["Todos", "Público", "Privado"], horizontal=True)
        busca = st.text_input("Buscar cliente")
    f = lista[lista["faixa"].isin(faixas or ["Alto", "Médio", "Baixo"])]
    if motivos:
        f = f[f["motivo_principal"].isin(motivos)]
    if empresas:
        f = f[f["empresa_grupo"].isin(empresas)]
    if tipo != "Todos":
        f = f[f["tipo"] == tipo]
    if busca:
        f = f[f["nome"].str.contains(busca, case=False) | (f["cliente_id"].astype(str) == busca)]

    esq, dir_ = st.columns([3, 1])
    with dir_:
        st.markdown("**Motivo principal (risco alto e médio)**")
        mot = pd.Series(r["motivos_em_risco"]).reindex(list(COR_MOTIVO)).fillna(0)
        fig = go.Figure(go.Bar(x=mot.values, y=mot.index, orientation="h",
                               marker_color=[COR_MOTIVO[m] for m in mot.index], text=mot.values.astype(int),
                               textposition="outside"))
        fig.update_layout(height=230, margin=dict(l=0, r=10, t=0, b=0), xaxis_visible=False,
                          xaxis_range=[0, max(mot.max(), 1) * 1.3],
                          yaxis=dict(autorange="reversed"), plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with esq:
        st.markdown(f"**{len(f)} clientes** · clique numa linha para abrir a ficha")
        tabela = f[["cliente_id", "nome", "empresa_grupo", "nota", "variacao_nota", "faixa", "motivo_principal",
                    "principal_sinal", "acao", "responsavel", "mensalidade"]].rename(columns={
            "cliente_id": "ID", "nome": "Cliente", "empresa_grupo": "Empresa", "nota": "Nota",
            "variacao_nota": "Δ mês", "faixa": "Faixa", "motivo_principal": "Motivo",
            "principal_sinal": "Principal sinal", "acao": "Ação sugerida", "responsavel": "Responsável",
            "mensalidade": "Mensalidade"})
        sel = st.dataframe(
            tabela, hide_index=True, width="stretch", height=520, on_select="rerun",
            selection_mode="single-row",
            column_config={
                "Nota": st.column_config.ProgressColumn("Nota", min_value=0, max_value=100, format="%.0f"),
                "Δ mês": st.column_config.NumberColumn(format="%+.0f"),
                "Mensalidade": st.column_config.NumberColumn(format="R$ %.0f"),
                "ID": st.column_config.NumberColumn(format="%d"),
            })
        if sel.selection.rows:
            abrir_cliente(int(tabela.iloc[sel.selection.rows[0]]["ID"]))
            st.rerun()


# ---------------- Página 2: ficha do cliente ----------------
def pagina_ficha() -> None:
    lista = carregar_lista()
    opcoes = lista["cliente_id"].tolist()
    rotulos = {int(r.cliente_id): f"{r.nome} · nota {r.nota:.0f}" for r in lista.itertuples()}
    atual = st.session_state.cliente or int(opcoes[0])
    cid = st.selectbox("Cliente", opcoes, index=opcoes.index(atual) if atual in opcoes else 0,
                       format_func=lambda c: rotulos.get(int(c), str(c)))
    st.session_state.cliente = int(cid)
    c = dados.cliente(int(cid))
    cad, risco = c["cadastro"], c["risco"]

    st.title(cad["nome"])
    st.markdown(f"{cad['empresa_grupo']} · {cad['tipo']} · {cad['cidade']} · {len(c['pontos'])} pontos · "
                f"{brl(cad['mensalidade'])}/mês · cliente desde {pd.Timestamp(cad['inicio_contrato']).strftime('%m/%Y')}")
    if risco is None:
        st.info("Cliente sem nota: não estava ativo na data de referência.")
        return

    a, b, d = st.columns([1.1, 1.6, 1.6])
    with a:
        fig = go.Figure(go.Indicator(
            mode="gauge+number", value=risco["nota"], number={"font": {"size": 44}},
            gauge={"axis": {"range": [0, 100]}, "bar": {"color": COR_FAIXA[risco["faixa"]]},
                   "steps": [{"range": [0, meta["faixas"]["Médio"]], "color": "#F1F5F9"},
                             {"range": [meta["faixas"]["Médio"], meta["faixas"]["Alto"]], "color": "#FEF3C7"},
                             {"range": [meta["faixas"]["Alto"], 100], "color": "#FFEDD5"}]}))
        fig.update_layout(height=210, margin=dict(l=30, r=30, t=20, b=0))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.markdown(chip(f"Risco {risco['faixa'].lower()}", COR_FAIXA[risco["faixa"]]) + " " +
                    chip(risco["motivo_principal"], COR_MOTIVO[risco["motivo_principal"]]), unsafe_allow_html=True)
        st.caption(f"Regras: {risco['nota_regras']:.0f} · Modelo: {risco['nota_modelo']:.0f}")
    with b:
        st.subheader("Por que essa nota")
        for f in risco["fatores"]:
            st.markdown(f"<div style='margin:6px 0'><b style='color:{COR_MOTIVO.get(f['categoria'], '#334155')}'>"
                        f"+{f['pontos']:.0f}</b> · {f['texto']}</div>", unsafe_allow_html=True)
        if not risco["fatores"]:
            st.write("Nenhum sinal relevante no momento.")
        if risco["protecoes"]:
            st.markdown("**A favor do cliente**")
            for p in risco["protecoes"]:
                st.markdown(f"- {p['texto']}")
    with d:
        st.subheader("Ação sugerida")
        st.markdown(f"**{risco['acao']}**  \n{risco['responsavel']} · em até {risco['prazo_horas']} h")
        for passo in risco["passos"]:
            st.markdown(f"- {passo}")
        for extra in risco["reforcos"]:
            st.warning(extra)
        with st.expander("Registrar o que foi feito"):
            with st.form(f"acao_{cid}", clear_on_submit=True):
                status = st.selectbox("Situação", ["Planejada", "Em andamento", "Concluída", "Sem sucesso"])
                obs = st.text_area("Observação")
                if st.form_submit_button("Registrar"):
                    dados.registrar_acao(int(cid), risco["acao"], risco["responsavel"], status, obs or None)
                    st.success("Ação registrada.")
        for reg in c["acoes_registradas"][:3]:
            st.caption(f"{reg['registrado_em'][:16].replace('T', ' ')} · {reg['status']} · {reg['observacao'] or ''}")

    st.divider()
    e1, e2 = st.columns([1, 2])
    with e1:
        st.subheader("Evolução da nota")
        ev = pd.DataFrame(c["evolucao"])
        ev["data_ref"] = pd.to_datetime(ev["data_ref"])
        fig = go.Figure(go.Scatter(x=ev["data_ref"], y=ev["nota"], mode="lines+markers",
                                   line=dict(color="#0F172A", width=2)))
        fig.add_hline(y=meta["faixas"]["Alto"], line_dash="dot", line_color=COR_FAIXA["Alto"],
                      annotation_text="risco alto", annotation_position="top left")
        fig.update_layout(height=260, margin=dict(l=0, r=0, t=10, b=0), yaxis_range=[0, 100],
                          plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with e2:
        st.subheader("Sinais por semana (últimos 6 meses)")
        lt = dados.linha_do_tempo(int(cid))
        sem = pd.DataFrame(lt["semanas"])
        sem["semana"] = pd.to_datetime(sem["semana"])
        fig = go.Figure()
        fig.add_bar(x=sem["semana"], y=sem["quedas"], name="Quedas", marker_color="#2563EB")
        fig.add_bar(x=sem["semana"], y=sem["instabilidades"], name="Instabilidades", marker_color="#93C5FD")
        fig.add_bar(x=sem["semana"], y=sem["chamados"], name="Chamados", marker_color="#7C3AED")
        fig.update_layout(barmode="group", height=260, margin=dict(l=0, r=0, t=10, b=0),
                          legend=dict(orientation="h", y=1.12), plot_bgcolor="rgba(0,0,0,0)")
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    g1, g2 = st.columns([2, 1])
    with g1:
        st.subheader("Últimos eventos")
        ev = pd.DataFrame(lt["ultimos_eventos"])
        if len(ev):
            ev["quando"] = pd.to_datetime(ev["quando"]).dt.strftime("%d/%m %H:%M")
            st.dataframe(ev.rename(columns={"quando": "Quando", "origem": "Sistema", "texto": "Evento"}),
                         hide_index=True, width="stretch")
    with g2:
        st.subheader("Faturas")
        fat = pd.DataFrame(lt["faturas"])
        if len(fat):
            fat["vencimento"] = pd.to_datetime(fat["vencimento"]).dt.strftime("%d/%m/%Y")
            st.dataframe(fat[["vencimento", "valor", "atraso_dias", "situacao"]].rename(columns={
                "vencimento": "Vencimento", "valor": "Valor", "atraso_dias": "Atraso (dias)", "situacao": "Situação"}),
                hide_index=True, width="stretch",
                column_config={"Valor": st.column_config.NumberColumn(format="R$ %.0f")})


# ---------------- Página 3: como a nota funciona ----------------
def pagina_modelo() -> None:
    st.title("Como a nota funciona")
    m = dados.metricas()
    st.markdown(
        f"A nota mistura duas partes com o mesmo peso: **regras ponderadas** (explicáveis, com limites "
        f"calibrados na própria base) e um **modelo de regressão logística** treinado no histórico. "
        f"Cada nota se divide entre os sinais que a formaram, e o motivo principal é a categoria que mais pesou.")
    st.subheader("Validação no tempo")
    st.caption(f"Treino com fotos mensais até {m['treino']['ate']} ({m['treino']['cancelamentos']} cancelamentos). "
               f"Teste de {m['periodo'][0]} a {m['periodo'][1]}, com cerca de {m['clientes_mes']} clientes ativos por mês. "
               "Base pequena: leia as contagens, não só as porcentagens.")
    linhas = []
    for nome, v in m["abordagens"].items():
        linhas.append({"Abordagem": nome, "AUC": v["auc"],
                       "Lista mensal": f"{v['lista_por_mes']} clientes",
                       "Cancelamentos encontrados na lista": f"{v['acertos_na_lista']} de {v['cancelamentos']}",
                       "Vezes melhor que sortear": v["lift"]})
    st.dataframe(pd.DataFrame(linhas), hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown("**O que aconteceu com cada faixa**")
        st.dataframe(pd.DataFrame([{"Faixa": k, "Clientes por mês": v["clientes_por_mes"],
                                    "Cancelaram em 60 dias": v["cancelaram"],
                                    "Taxa": f"{(v['taxa'] or 0) * 100:.1f}%"} for k, v in m["faixas"].items()]),
                     hide_index=True, width="stretch")
    with c2:
        mo = m["motivo"]
        st.markdown("**O motivo apontado bate com o declarado?**")
        st.metric("Motivo certo", f"{mo['acertos']} de {mo['avaliados']}",
                  help="Entre clientes que cancelaram e estavam em risco alto ou médio. "
                       f"Outros {mo['fora_do_alcance']} declararam motivos que nenhum sistema mostra "
                       "(ex.: encerramento das atividades).")
    vc = m.get("validacao_cega")
    if vc:
        st.subheader("Validação cega")
        st.markdown(
            f"A base simulada guarda à parte quem cancela **depois** da data de corte. Dos "
            f"{vc['cancelamentos_futuros']} clientes que cancelaram nos 60 dias seguintes, "
            f"**{vc['em_alto_ou_medio']} estavam em risco alto ou médio** ({vc['clientes_alto_ou_medio']} de "
            f"{vc['total_clientes']} clientes), e {vc['acertos_na_lista']} na lista dos {vc['lista']} primeiros. "
            f"Posições no ranking: {', '.join(map(str, vc['posicoes_no_ranking']))}.")
    with st.expander("Regras calibradas e pesos do modelo"):
        mod = dados.modelo()
        st.dataframe(pd.DataFrame(mod["regras"]), hide_index=True, width="stretch")
        st.dataframe(pd.DataFrame(mod["coeficientes"]), hide_index=True, width="stretch")


{"Clientes em risco": pagina_lista, "Ficha do cliente": pagina_ficha, "Como a nota funciona": pagina_modelo}[pagina]()

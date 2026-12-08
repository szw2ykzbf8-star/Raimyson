import base64
import json
import streamlit as st
import pandas as pd
import datetime
from zoneinfo import ZoneInfo
from modules.auth import requer_permissao
from modules.google_sheets import ler_df, escrever_df

usuario = requer_permissao("configuracoes")

st.title("🔧 Recuperação de Cotação")
st.warning("⚠️ Ferramenta de recuperação de dados. Use com cuidado.")

_TZ_BR = ZoneInfo("America/Sao_Paulo")


def _safe_int(v):
    try:
        return int(float(v)) if str(v).strip() not in ("", "nan") else 0
    except Exception:
        return 0


def _encode_backup_unenc(data: dict) -> bytes:
    raw = json.dumps(data, ensure_ascii=False).encode()
    return b"COTBKP0:" + base64.b64encode(raw)


def _slugify(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return "".join(c if c.isalnum() else "_" for c in s).strip("_")


def _data_str(val):
    try:
        return str(val)[:10]
    except Exception:
        return "desconhecida"


# ── Carregar dados ─────────────────────────────────────────────────────────────
df_cotacoes     = ler_df("cotacoes")
df_respostas    = ler_df("respostas")
df_tokens       = ler_df("cotacao_tokens")
df_fornecedores = ler_df("fornecedores")
df_produtos     = ler_df("produtos")
df_pedidos      = ler_df("pedidos")
df_itens        = ler_df("itens_pedido")

if df_cotacoes.empty:
    st.error("Nenhuma cotação encontrada.")
    st.stop()

# ── Selecionar cotação ─────────────────────────────────────────────────────────
opcoes_cot = {
    _safe_int(r["id"]): str(r.get("nome") or f"Cotação #{r['id']}")
    for _, r in df_cotacoes.iterrows()
}
cot_id = st.selectbox(
    "Selecione a cotação com problema:",
    options=list(opcoes_cot.keys()),
    format_func=lambda x: f"#{x} — {opcoes_cot[x]}",
)

# ── Mapas de nomes ─────────────────────────────────────────────────────────────
forn_map = {}
if not df_fornecedores.empty:
    for _, r in df_fornecedores.iterrows():
        forn_map[_safe_int(r["id"])] = str(r.get("nome_fantasia") or r.get("razao_social") or f"#{r['id']}")

prod_map = {}
if not df_produtos.empty:
    for _, r in df_produtos.iterrows():
        prod_map[_safe_int(r["id"])] = str(r.get("descricao", f"#{r['id']}"))

st.markdown("---")

# ══════════════════════════════════════════════════════════════════════════════
# PARTE 1 — PEDIDOS (quantidades)
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("1️⃣ Pedidos vinculados (quantidades)")

pedidos_cot = pd.DataFrame()
if not df_pedidos.empty and "cotacao_id" in df_pedidos.columns:
    pedidos_cot = df_pedidos[df_pedidos["cotacao_id"].apply(_safe_int) == cot_id].copy()

if pedidos_cot.empty:
    st.info("Nenhum pedido vinculado a esta cotação.")
else:
    pedidos_cot["_data_criacao"] = pedidos_cot["data_criacao"].apply(_data_str)
    datas_ped = sorted(pedidos_cot["_data_criacao"].unique().tolist(), reverse=True)

    resumo_ped = pedidos_cot.groupby(["_data_criacao", "unidade"]).size().reset_index(name="qtd_pedidos")
    st.dataframe(
        resumo_ped.rename(columns={"_data_criacao": "Data criação", "unidade": "Unidade", "qtd_pedidos": "Pedidos"}),
        hide_index=True, use_container_width=True,
    )

    st.write(f"**Total de pedidos:** {len(pedidos_cot)} | **Datas:** {', '.join(datas_ped)}")

    data_manter_ped = st.selectbox(
        "Data de criação dos pedidos a MANTER (quantidades corretas):",
        options=datas_ped,
        key="data_ped_manter",
        help="Selecione a data do Excel que você importou com as quantidades corretas (07/12).",
    )

    peds_manter  = pedidos_cot[pedidos_cot["_data_criacao"] == data_manter_ped]
    peds_remover = pedidos_cot[pedidos_cot["_data_criacao"] != data_manter_ped]

    col1, col2 = st.columns(2)
    col1.metric("Pedidos que ficam", len(peds_manter))
    col2.metric("Pedidos que serão desconectados", len(peds_remover))

    if not peds_remover.empty:
        unidades_remover = sorted(peds_remover["unidade"].unique().tolist())
        st.caption(f"Unidades que serão desconectadas: {', '.join(unidades_remover)}")
        st.info("Os pedidos removidos voltam para 'bloqueado' e podem ser usados em nova cotação.")

        if st.button("🗑️ Desconectar pedidos de outras datas desta cotação",
                     key="btn_limpar_peds", type="primary"):
            try:
                ids_remover = set(peds_remover["id"].tolist())
                df_peds_upd = df_pedidos.copy()
                mask = df_peds_upd["id"].isin(ids_remover)
                df_peds_upd.loc[mask, "cotacao_id"] = ""
                df_peds_upd.loc[mask, "status"]     = "bloqueado"
                escrever_df("pedidos", df_peds_upd)
                st.cache_data.clear()
                st.success(f"✅ {len(ids_remover)} pedido(s) desconectado(s). Recarregando...")
                st.rerun()
            except Exception as e:
                st.error(f"Erro: {e}")
    else:
        st.success("✅ Todos os pedidos desta cotação são da mesma data.")

st.markdown("---")

# ══════════════════════════════════════════════════════════════════════════════
# PARTE 2 — RESPOSTAS (preços dos fornecedores)
# ══════════════════════════════════════════════════════════════════════════════
st.subheader("2️⃣ Respostas dos fornecedores (preços)")

respostas_cot = pd.DataFrame()
if not df_respostas.empty and "cotacao_id" in df_respostas.columns:
    respostas_cot = df_respostas[df_respostas["cotacao_id"].apply(_safe_int) == cot_id].copy()

if respostas_cot.empty:
    st.info("Nenhuma resposta de fornecedor para esta cotação.")
else:
    respostas_cot["_data"] = respostas_cot["data_resposta"].apply(_data_str)
    datas_resp = sorted(respostas_cot["_data"].unique().tolist(), reverse=True)
    st.write(f"**Datas com respostas:** {', '.join(datas_resp)}")

    fornecedores_cot = sorted(respostas_cot["fornecedor_id"].apply(_safe_int).unique().tolist())

    for fid in fornecedores_cot:
        nome_forn  = forn_map.get(fid, f"Fornecedor #{fid}")
        resps_forn = respostas_cot[respostas_cot["fornecedor_id"].apply(_safe_int) == fid]

        with st.expander(f"**{nome_forn}** — {len(resps_forn)} resposta(s)", expanded=True):
            por_data = resps_forn.groupby("_data").size().reset_index(name="qtd")
            st.dataframe(por_data.rename(columns={"_data": "Data", "qtd": "Qtd"}),
                         hide_index=True, use_container_width=True)

            data_manter = st.selectbox(
                f"Data a MANTER para {nome_forn}:",
                options=sorted(resps_forn["_data"].unique().tolist(), reverse=True),
                key=f"data_sel_{cot_id}_{fid}",
            )

            resps_manter  = resps_forn[resps_forn["_data"] == data_manter]
            resps_deletar = resps_forn[resps_forn["_data"] != data_manter]

            col1, col2 = st.columns(2)
            col1.metric("Respostas que ficam", len(resps_manter))
            col2.metric("Respostas removidas", len(resps_deletar))

            if len(resps_deletar) > 0:
                if st.button(f"🗑️ Remover respostas de outras datas — {nome_forn}",
                             key=f"limpar_{cot_id}_{fid}", type="primary"):
                    try:
                        df_todas  = ler_df("respostas")
                        ids_manter = set(resps_manter["id"].tolist())
                        df_novo = df_todas[
                            ~(
                                (df_todas["cotacao_id"].apply(_safe_int) == cot_id) &
                                (df_todas["fornecedor_id"].apply(_safe_int) == fid) &
                                (~df_todas["id"].isin(ids_manter))
                            )
                        ].reset_index(drop=True)
                        escrever_df("respostas", df_novo)
                        st.cache_data.clear()
                        st.success(f"✅ Respostas antigas removidas para {nome_forn}. Recarregando...")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Erro: {e}")
            else:
                st.success("✅ Apenas uma data de resposta para este fornecedor.")

            # Download .cotbkp
            st.markdown("---")
            token_str = ""
            if not df_tokens.empty:
                tok_rows = df_tokens[
                    (df_tokens["cotacao_id"].apply(_safe_int) == cot_id) &
                    (df_tokens["fornecedor_id"].apply(_safe_int) == fid)
                ]
                if not tok_rows.empty:
                    token_str = str(tok_rows.iloc[0]["token"])

            itens_bkp = {}
            for _, rr in resps_manter.iterrows():
                pid = str(_safe_int(rr["produto_id"]))
                itens_bkp[pid] = {
                    "status":            "Atende",
                    "preco":             float(rr.get("preco", 0)),
                    "tipo_embalagem":    str(rr.get("tipo_embalagem", "")),
                    "qtd_por_embalagem": float(rr.get("qtd_por_embalagem", 1)),
                    "marca":             str(rr.get("marca", "")),
                    "observacao":        str(rr.get("observacao", "")),
                }
            bkp_bytes = _encode_backup_unenc({
                "cotacao_id": cot_id, "fornecedor_id": fid,
                "token": token_str, "itens": itens_bkp,
            })
            fname = f"cotacao_{cot_id}_{_slugify(nome_forn)}_{data_manter.replace('-','')}.cotbkp"
            st.download_button(
                f"💾 Baixar .cotbkp — {nome_forn}",
                data=bkp_bytes, file_name=fname,
                mime="application/octet-stream",
                key=f"dl_{cot_id}_{fid}",
            )

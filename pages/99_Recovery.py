import base64
import json
import streamlit as st
import pandas as pd
import datetime
from zoneinfo import ZoneInfo
from modules.auth import requer_permissao
from modules.google_sheets import ler_df, escrever_df, get_sheet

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


# ── Carregar dados ─────────────────────────────────────────────────────────────
df_cotacoes     = ler_df("cotacoes")
df_respostas    = ler_df("respostas")
df_tokens       = ler_df("cotacao_tokens")
df_fornecedores = ler_df("fornecedores")
df_produtos     = ler_df("produtos")

if df_cotacoes.empty:
    st.error("Nenhuma cotação encontrada.")
    st.stop()

# ── Selecionar cotação ─────────────────────────────────────────────────────────
opcoes_cot = {
    _safe_int(r["id"]): str(r.get("nome") or f"Cotação #{r['id']}")
    for _, r in df_cotacoes.iterrows()
}
cot_label = st.selectbox(
    "Selecione a cotação com problema:",
    options=list(opcoes_cot.keys()),
    format_func=lambda x: f"#{x} — {opcoes_cot[x]}",
)
cot_id = cot_label

if df_respostas.empty or "cotacao_id" not in df_respostas.columns:
    st.info("Nenhuma resposta encontrada no banco.")
    st.stop()

respostas_cot = df_respostas[
    df_respostas["cotacao_id"].apply(_safe_int) == cot_id
].copy()

if respostas_cot.empty:
    st.info("Nenhuma resposta para esta cotação.")
    st.stop()

# ── Extrair data de cada resposta ──────────────────────────────────────────────
def _data_resposta(val):
    try:
        s = str(val)[:10]  # "YYYY-MM-DD"
        return s
    except Exception:
        return "desconhecida"

respostas_cot["_data"] = respostas_cot["data_resposta"].apply(_data_resposta)

# ── Mapa de nomes ──────────────────────────────────────────────────────────────
forn_map = {}
if not df_fornecedores.empty:
    for _, r in df_fornecedores.iterrows():
        forn_map[_safe_int(r["id"])] = str(r.get("nome_fantasia") or r.get("razao_social") or f"#{r['id']}")

prod_map = {}
if not df_produtos.empty:
    for _, r in df_produtos.iterrows():
        prod_map[_safe_int(r["id"])] = str(r.get("descricao", f"#{r['id']}"))

# ── Resumo por fornecedor e data ───────────────────────────────────────────────
st.subheader(f"Respostas da cotação #{cot_id} — {opcoes_cot.get(cot_id, '')}")

datas_disponiveis = sorted(respostas_cot["_data"].unique().tolist(), reverse=True)
st.write(f"**Datas com respostas:** {', '.join(datas_disponiveis)}")

fornecedores_cot = sorted(respostas_cot["fornecedor_id"].apply(_safe_int).unique().tolist())

for fid in fornecedores_cot:
    nome_forn = forn_map.get(fid, f"Fornecedor #{fid}")
    resps_forn = respostas_cot[respostas_cot["fornecedor_id"].apply(_safe_int) == fid]

    with st.expander(f"**{nome_forn}** — {len(resps_forn)} resposta(s)", expanded=True):
        # Mostrar contagem por data
        por_data = resps_forn.groupby("_data").size().reset_index(name="qtd")
        st.dataframe(por_data.rename(columns={"_data": "Data", "qtd": "Qtd respostas"}),
                     hide_index=True, use_container_width=True)

        # Selecionar data para MANTER
        data_manter = st.selectbox(
            f"Data a MANTER para {nome_forn}:",
            options=sorted(resps_forn["_data"].unique().tolist(), reverse=True),
            key=f"data_sel_{cot_id}_{fid}",
        )

        resps_manter  = resps_forn[resps_forn["_data"] == data_manter]
        resps_deletar = resps_forn[resps_forn["_data"] != data_manter]

        col1, col2 = st.columns(2)
        col1.metric("Respostas que ficam", len(resps_manter))
        col2.metric("Respostas que serão removidas", len(resps_deletar), delta_color="inverse")

        if not resps_deletar.empty:
            st.caption(f"Produtos que serão removidos: {', '.join([prod_map.get(_safe_int(p), str(p)) for p in resps_deletar['produto_id'].tolist()])}")

        # Botão de limpeza
        btn_key = f"limpar_{cot_id}_{fid}"
        if len(resps_deletar) > 0:
            if st.button(f"🗑️ Remover respostas de outras datas para {nome_forn}",
                         key=btn_key, type="primary"):
                try:
                    df_todas = ler_df("respostas")
                    # Manter: todas as respostas que NÃO são deste fornecedor nesta cotação
                    # + as respostas deste fornecedor que são da data selecionada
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
                    st.success(f"✅ Respostas de outras datas removidas para {nome_forn}. Recarregando...")
                    st.rerun()
                except Exception as e:
                    st.error(f"Erro: {e}")
        else:
            st.success("✅ Este fornecedor já tem respostas apenas de uma data.")

        # Gerar .cotbkp para download
        st.markdown("---")
        st.caption("**Download .cotbkp** (backup das respostas mantidas)")

        # Buscar token deste fornecedor nesta cotação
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

        bkp_data = {
            "cotacao_id":    cot_id,
            "fornecedor_id": fid,
            "token":         token_str,
            "itens":         itens_bkp,
        }
        bkp_bytes = _encode_backup_unenc(bkp_data)
        fname = f"cotacao_{cot_id}_{_slugify(nome_forn)}_{data_manter.replace('-','')}.cotbkp"

        st.download_button(
            f"💾 Baixar .cotbkp — {nome_forn}",
            data=bkp_bytes,
            file_name=fname,
            mime="application/octet-stream",
            key=f"dl_{cot_id}_{fid}",
        )

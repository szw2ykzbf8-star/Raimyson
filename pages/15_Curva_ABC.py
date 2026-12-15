import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import datetime
import difflib
import unicodedata
import re
from modules.auth import requer_permissao
from modules.google_sheets import ler_df, append_linha, atualizar_linha, get_next_id
from modules.produto_helpers import form_novo_produto
from modules.database import get_engine
from sqlalchemy import text as _sql

usuario = requer_permissao("curva_abc")

st.title("📊 Curva ABC — Análise de Compras")

aba_importar, aba_mapeamento, aba_abc, aba_precos, aba_ia = st.tabs([
    "📥 Importar XMLs", "🔗 Mapeamento", "📊 Curva ABC",
    "📈 Evolução de Preços", "🤖 Análise IA",
])


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def _chaves_importadas() -> set:
    engine = get_engine()
    with engine.connect() as conn:
        rows = conn.execute(_sql('SELECT DISTINCT "nfe_chave" FROM "nfe_itens"')).fetchall()
    return {r[0] for r in rows}


def _hoteis_por_cnpj() -> dict:
    """Retorna {cnpj: nome_hotel} a partir da tabela unidades."""
    df = ler_df("unidades")
    if df.empty:
        return {}
    return {str(r["cnpj"]).replace(".", "").replace("/", "").replace("-", ""): str(r["nome_fantasia"] or r["nome"])
            for _, r in df.iterrows() if str(r.get("cnpj", "")).strip()}


def _gravar_itens(itens: list[dict], hoteis_cnpj: dict, mapeamentos: dict):
    """Grava lista de itens em nfe_itens, resolvendo hotel e mapeamento."""
    if not itens:
        return
    engine = get_engine()
    with engine.begin() as conn:
        for item in itens:
            prox_id = get_next_id("nfe_itens")
            cnpj_dest = item["cnpj_destinatario"].replace(".", "").replace("/", "").replace("-", "")
            hotel = hoteis_cnpj.get(cnpj_dest, item["cnpj_destinatario"])
            map_key = (item["cnpj_emitente"], item["nfe_cprod"])
            produto_id = mapeamentos.get(map_key, {}).get("produto_id", "")
            fator = 1.0
            vn = item["valor_unitario"]

            conn.execute(_sql("""
                INSERT INTO "nfe_itens"
                  (id, nfe_chave, numero_item, data_emissao, cnpj_emitente, nome_emitente,
                   cnpj_destinatario, hotel, numero_nf, nfe_cprod, descricao_produto,
                   ncm, unidade_nf, quantidade, valor_unitario, valor_total,
                   produto_id, fator, valor_normalizado)
                VALUES
                  (:id,:chave,:nitem,:data,:cnpj_e,:nome_e,
                   :cnpj_d,:hotel,:nnf,:cprod,:xprod,
                   :ncm,:ucom,:qcom,:vun,:vprod,
                   :pid,:fat,:vn)
            """), {
                "id":    str(prox_id),
                "chave": item["nfe_chave"],
                "nitem": item["numero_item"],
                "data":  item["data_emissao"],
                "cnpj_e": item["cnpj_emitente"],
                "nome_e": item["nome_emitente"],
                "cnpj_d": item["cnpj_destinatario"],
                "hotel":  hotel,
                "nnf":    item["numero_nf"],
                "cprod":  item["nfe_cprod"],
                "xprod":  item["descricao_produto"],
                "ncm":    item["ncm"],
                "ucom":   item["unidade_nf"],
                "qcom":   str(item["quantidade"]),
                "vun":    str(item["valor_unitario"]),
                "vprod":  str(item["valor_total"]),
                "pid":    produto_id,
                "fat":    str(fator),
                "vn":     str(vn),
            })


def _carregar_mapeamentos() -> dict:
    """Retorna {(cnpj_emitente, nfe_cprod): {produto_id, fator}}."""
    df = ler_df("nfe_mapeamento")
    if df.empty:
        return {}
    result = {}
    for _, r in df.iterrows():
        key = (str(r.get("fornecedor_id", "")), str(r.get("nfe_cprod", "")))
        result[key] = {"produto_id": str(r.get("produto_id", "")), "fator": str(r.get("fator", "1"))}
    return result


def _normalizar_texto(s: str) -> str:
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()


def _sugerir_produto(descricao_nfe: str, opcoes_prods: dict) -> tuple:
    """Retorna (index_em_lista_prods, score) com index=0 se nenhuma sugestão boa."""
    nfe_norm = _normalizar_texto(descricao_nfe)
    nfe_palavras = set(nfe_norm.split())
    melhor_idx, melhor_score = 0, 0.0
    for i, nome_prod in enumerate(opcoes_prods.keys()):
        prod_norm = _normalizar_texto(nome_prod)
        prod_palavras = set(prod_norm.split())
        # Jaccard sobre palavras
        uniao = len(nfe_palavras | prod_palavras)
        jaccard = len(nfe_palavras & prod_palavras) / uniao if uniao else 0
        # SequenceMatcher nos textos completos
        seq = difflib.SequenceMatcher(None, nfe_norm, prod_norm).ratio()
        score = max(jaccard, seq)
        if score > melhor_score:
            melhor_score = score
            melhor_idx = i + 1  # +1 pois lista_prods[0] = "— selecione —"
    return (melhor_idx, melhor_score) if melhor_score >= 0.45 else (0, 0.0)


def _df_nfe_itens() -> pd.DataFrame:
    engine = get_engine()
    with engine.connect() as conn:
        rows  = conn.execute(_sql('SELECT * FROM "nfe_itens"')).fetchall()
        cols  = conn.execute(_sql('SELECT * FROM "nfe_itens" LIMIT 0')).keys()
    if not rows:
        return pd.DataFrame()
    df = pd.DataFrame(rows, columns=list(cols))
    for c in ["quantidade", "valor_unitario", "valor_total", "fator", "valor_normalizado"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    return df


# ─────────────────────────────────────────────────────────────────────────────
# ABA 1 — IMPORTAR
# ─────────────────────────────────────────────────────────────────────────────
with aba_importar:
    st.subheader("Importar XMLs do Google Drive")
    st.markdown(
        "O sistema lê a pasta **NFe_Compras** do Drive e processa apenas as notas ainda não importadas. "
        "Os arquivos XML ficam no Drive — nada é copiado para o banco."
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        if st.button("🔄 Verificar XMLs novos no Drive", use_container_width=True):
            with st.spinner("Conectando ao Google Drive..."):
                try:
                    from modules.drive_reader import listar_arquivos_drive
                    arquivos = listar_arquivos_drive()
                    chaves_existentes = _chaves_importadas()
                    novos = [a for a in arquivos if not a["chave_nome"] or a["chave_nome"] not in chaves_existentes]
                    st.session_state["_nfe_arquivos_total"] = len(arquivos)
                    st.session_state["_nfe_arquivos_novos"] = novos
                    st.session_state["_nfe_verificado"] = True
                except Exception as e:
                    st.error(f"Erro ao conectar ao Drive: {e}")

    if st.session_state.get("_nfe_verificado"):
        total  = st.session_state.get("_nfe_arquivos_total", 0)
        novos  = st.session_state.get("_nfe_arquivos_novos", [])
        ja_imp = total - len(novos)
        col_a, col_b, col_c = st.columns(3)
        col_a.metric("Total no Drive", total)
        col_b.metric("Já importados", ja_imp)
        col_c.metric("Novos para importar", len(novos))

        if novos:
            if st.button(f"⬇️ Importar {len(novos)} arquivo(s) novo(s)", type="primary", use_container_width=True):
                from modules.drive_reader import baixar_arquivo
                from modules.nfe_parser import parse_nfe_xml
                hoteis_cnpj = _hoteis_por_cnpj()
                mapeamentos = _carregar_mapeamentos()
                chaves_existentes = _chaves_importadas()
                total_itens = 0
                progresso = st.progress(0)
                for i, arq in enumerate(novos):
                    try:
                        conteudo = baixar_arquivo(arq["id"])
                        itens = parse_nfe_xml(conteudo)
                        # Filtra chaves já importadas (pode haver ZIP com notas mistas)
                        itens_novos = [it for it in itens if it["nfe_chave"] not in chaves_existentes]
                        if itens_novos:
                            _gravar_itens(itens_novos, hoteis_cnpj, mapeamentos)
                            for it in itens_novos:
                                chaves_existentes.add(it["nfe_chave"])
                            total_itens += len(itens_novos)
                    except Exception as e:
                        st.warning(f"Erro em {arq['name']}: {e}")
                    progresso.progress((i + 1) / len(novos))

                st.success(f"✅ Importação concluída — {total_itens} itens de {len(novos)} nota(s) gravados.")
                st.session_state["_nfe_verificado"] = False
                st.cache_data.clear()
                st.rerun()
        else:
            st.info("Nenhuma nota nova encontrada. O banco está atualizado.")

    with col2:
        engine = get_engine()
        with engine.connect() as conn:
            cnt = conn.execute(_sql('SELECT COUNT(DISTINCT "nfe_chave") FROM "nfe_itens"')).scalar() or 0
        st.metric("Notas no banco", cnt)


# ─────────────────────────────────────────────────────────────────────────────
# ABA 2 — MAPEAMENTO
# ─────────────────────────────────────────────────────────────────────────────
with aba_mapeamento:
    st.subheader("Mapeamento de Produtos NFe → Cadastro")
    st.markdown(
        "Produtos das notas fiscais que ainda não foram vinculados ao cadastro do sistema. "
        "Faça a associação uma vez — nas próximas importações o sistema resolve automaticamente."
    )

    df_nfe = _df_nfe_itens()
    if df_nfe.empty:
        st.info("Nenhuma nota importada ainda.")
        st.stop()

    sub_pendentes, sub_ignorados = st.tabs(["🔗 Pendentes de mapeamento", "🚫 Itens ignorados"])

    with sub_pendentes:
        nao_mapeados = df_nfe[df_nfe["produto_id"].astype(str).str.strip().isin(["", "nan"])].copy()
        nao_mapeados = nao_mapeados.drop_duplicates(subset=["cnpj_emitente", "nfe_cprod"])

        if nao_mapeados.empty:
            st.success("✅ Todos os produtos já estão mapeados!")
        else:
            _ITENS_PAG = 20
            total_pag = max(1, (len(nao_mapeados) + _ITENS_PAG - 1) // _ITENS_PAG)
            if "mapeamento_pag" not in st.session_state:
                st.session_state["mapeamento_pag"] = 0
            pag = min(st.session_state["mapeamento_pag"], total_pag - 1)
            st.session_state["mapeamento_pag"] = pag
            inicio = pag * _ITENS_PAG
            fim = min(inicio + _ITENS_PAG, len(nao_mapeados))

            col_nav1, col_nav2, col_nav3 = st.columns([1, 3, 1])
            with col_nav1:
                if st.button("⬅️ Anterior", disabled=pag == 0, use_container_width=True):
                    st.session_state["mapeamento_pag"] -= 1
                    st.rerun()
            with col_nav2:
                st.markdown(
                    f"<div style='text-align:center; padding-top:6px'>"
                    f"<b>{len(nao_mapeados)}</b> pendentes &nbsp;·&nbsp; Página <b>{pag+1}</b> de <b>{total_pag}</b>"
                    f" &nbsp;(itens {inicio+1}–{fim})</div>",
                    unsafe_allow_html=True,
                )
            with col_nav3:
                if st.button("Próximo ➡️", disabled=pag >= total_pag - 1, use_container_width=True):
                    st.session_state["mapeamento_pag"] += 1
                    st.rerun()

            df_prods = ler_df("produtos")
            opcoes_prods = {f"{r['descricao']} ({r.get('apresentacao','')})": str(r["id"])
                            for _, r in df_prods.iterrows() if str(r.get("ativo", "True")) == "True"}
            lista_prods  = ["— selecione —"] + list(opcoes_prods.keys())

            pagina_df = nao_mapeados.iloc[inicio:fim]
            for i, (_, row) in enumerate(pagina_df.iterrows()):
                idx = inicio + i
                with st.expander(f"🔍 {row['descricao_produto']} | {row['nome_emitente']} | {row['unidade_nf']}", expanded=i == 0):
                    _idx_sug, _score_sug = _sugerir_produto(row["descricao_produto"], opcoes_prods)
                    sel = st.selectbox("Produto no cadastro", lista_prods,
                                       index=_idx_sug,
                                       key=f"map_prod_{idx}_{row['nfe_cprod']}")
                    if _idx_sug > 0:
                        st.caption(f"💡 Sugestão automática · {_score_sug:.0%} de similaridade")
                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        salvar = sel != "— selecione —" and st.button("💾 Salvar mapeamento", key=f"map_btn_{idx}", use_container_width=True)
                    with col_btn2:
                        ignorar = st.button("🚫 Ignorar este item", key=f"map_ign_{idx}", use_container_width=True)

                    if salvar:
                        prod_id = opcoes_prods[sel]
                        df_map = ler_df("nfe_mapeamento")
                        existe = df_map[
                            (df_map["fornecedor_id"].astype(str) == str(row["cnpj_emitente"])) &
                            (df_map["nfe_cprod"].astype(str) == str(row["nfe_cprod"]))
                        ]
                        if not existe.empty:
                            atualizar_linha("nfe_mapeamento", str(existe.iloc[0]["id"]),
                                            {"produto_id": prod_id, "fator": "1"})
                        else:
                            nid = get_next_id("nfe_mapeamento")
                            append_linha("nfe_mapeamento", [str(nid), row["cnpj_emitente"],
                                                            row["nfe_cprod"], prod_id, "1"])
                        engine = get_engine()
                        with engine.begin() as conn:
                            conn.execute(_sql("""
                                UPDATE "nfe_itens"
                                   SET "produto_id" = :pid,
                                       "fator" = '1',
                                       "valor_normalizado" = CAST("valor_unitario" AS FLOAT)
                                 WHERE "cnpj_emitente" = :ce AND "nfe_cprod" = :cp
                            """), {"pid": prod_id, "ce": row["cnpj_emitente"], "cp": row["nfe_cprod"]})
                        st.success("Mapeamento salvo e aplicado retroativamente.")
                        st.cache_data.clear()
                        st.rerun()

                    if ignorar:
                        df_map = ler_df("nfe_mapeamento")
                        existe = df_map[
                            (df_map["fornecedor_id"].astype(str) == str(row["cnpj_emitente"])) &
                            (df_map["nfe_cprod"].astype(str) == str(row["nfe_cprod"]))
                        ]
                        if not existe.empty:
                            atualizar_linha("nfe_mapeamento", str(existe.iloc[0]["id"]),
                                            {"produto_id": "IGNORAR", "fator": "1"})
                        else:
                            nid = get_next_id("nfe_mapeamento")
                            append_linha("nfe_mapeamento", [str(nid), row["cnpj_emitente"],
                                                            row["nfe_cprod"], "IGNORAR", "1"])
                        engine = get_engine()
                        with engine.begin() as conn:
                            conn.execute(_sql("""
                                UPDATE "nfe_itens"
                                   SET "produto_id" = 'IGNORAR', "fator" = '1',
                                       "valor_normalizado" = CAST("valor_unitario" AS FLOAT)
                                 WHERE "cnpj_emitente" = :ce AND "nfe_cprod" = :cp
                            """), {"ce": row["cnpj_emitente"], "cp": row["nfe_cprod"]})
                        st.rerun()

                    with st.expander("➕ Cadastrar novo produto"):
                        form_novo_produto(f"abc_map_{idx}")

    with sub_ignorados:
        ignorados = df_nfe[df_nfe["produto_id"].astype(str).str.strip() == "IGNORAR"].copy()
        ignorados = ignorados.drop_duplicates(subset=["cnpj_emitente", "nfe_cprod"]).reset_index(drop=True)

        if ignorados.empty:
            st.info("Nenhum item ignorado.")
        else:
            st.caption(f"{len(ignorados)} item(ns) marcado(s) como 'Ignorar'. Clique em Reativar para colocar de volta na fila.")

            _IGN_PAG = 20
            _ign_total_pag = max(1, (len(ignorados) + _IGN_PAG - 1) // _IGN_PAG)
            if "ignorados_pag" not in st.session_state:
                st.session_state["ignorados_pag"] = 0
            _ign_pag = min(st.session_state["ignorados_pag"], _ign_total_pag - 1)
            st.session_state["ignorados_pag"] = _ign_pag
            _ign_inicio = _ign_pag * _IGN_PAG
            _ign_fim = min(_ign_inicio + _IGN_PAG, len(ignorados))

            _ci1, _ci2, _ci3 = st.columns([1, 3, 1])
            with _ci1:
                if st.button("⬅️ Anterior", key="ign_prev", disabled=_ign_pag == 0, use_container_width=True):
                    st.session_state["ignorados_pag"] -= 1
                    st.rerun()
            with _ci2:
                st.markdown(
                    f"<div style='text-align:center;padding-top:6px'>"
                    f"Página <b>{_ign_pag+1}</b> de <b>{_ign_total_pag}</b>"
                    f" &nbsp;(itens {_ign_inicio+1}–{_ign_fim})</div>",
                    unsafe_allow_html=True,
                )
            with _ci3:
                if st.button("Próximo ➡️", key="ign_next", disabled=_ign_pag >= _ign_total_pag - 1, use_container_width=True):
                    st.session_state["ignorados_pag"] += 1
                    st.rerun()

            _df_prods_ign = ler_df("produtos")
            _opcoes_ign = {f"{r['descricao']} ({r.get('apresentacao','')})": str(r["id"])
                           for _, r in _df_prods_ign.iterrows() if str(r.get("ativo", "True")) == "True"}
            _lista_ign = ["— selecione —"] + list(_opcoes_ign.keys())

            for _ii, (_, _ign_row) in enumerate(ignorados.iloc[_ign_inicio:_ign_fim].iterrows()):
                _item_idx = _ign_inicio + _ii
                _expandido = st.session_state.get("reativando_idx") == _item_idx

                _c_desc, _c_btn = st.columns([4, 1])
                with _c_desc:
                    st.write(f"**{_ign_row['descricao_produto']}** · {_ign_row['nome_emitente']} · {_ign_row['unidade_nf']}")
                with _c_btn:
                    if not _expandido:
                        if st.button("↩️ Reativar", key=f"reativ_{_item_idx}", use_container_width=True):
                            st.session_state["reativando_idx"] = _item_idx
                            st.rerun()
                    else:
                        if st.button("✖ Cancelar", key=f"reativ_cancel_{_item_idx}", use_container_width=True):
                            st.session_state.pop("reativando_idx", None)
                            st.rerun()

                if _expandido:
                    with st.container(border=True):
                        _idx_sug, _score_sug = _sugerir_produto(_ign_row["descricao_produto"], _opcoes_ign)
                        _sel = st.selectbox(
                            "Qual produto corresponde?",
                            _lista_ign,
                            index=_idx_sug,
                            key=f"reativ_sel_{_item_idx}",
                        )
                        if _idx_sug > 0:
                            st.caption(f"💡 Sugestão automática · {_score_sug:.0%} de similaridade")
                        _rb1, _rb2 = st.columns(2)
                        with _rb1:
                            _pode_salvar = _sel != "— selecione —"
                            if st.button("💾 Salvar e mapear", key=f"reativ_salvar_{_item_idx}",
                                         type="primary", disabled=not _pode_salvar, use_container_width=True):
                                _prod_id = _opcoes_ign[_sel]
                                _df_map_ig = ler_df("nfe_mapeamento")
                                _ex_ig = _df_map_ig[
                                    (_df_map_ig["fornecedor_id"].astype(str) == str(_ign_row["cnpj_emitente"])) &
                                    (_df_map_ig["nfe_cprod"].astype(str) == str(_ign_row["nfe_cprod"]))
                                ]
                                if not _ex_ig.empty:
                                    atualizar_linha("nfe_mapeamento", str(_ex_ig.iloc[0]["id"]),
                                                    {"produto_id": _prod_id, "fator": "1"})
                                else:
                                    _nid = get_next_id("nfe_mapeamento")
                                    append_linha("nfe_mapeamento", [str(_nid), _ign_row["cnpj_emitente"],
                                                                    _ign_row["nfe_cprod"], _prod_id, "1"])
                                with get_engine().begin() as _conn_ig:
                                    _conn_ig.execute(_sql("""
                                        UPDATE "nfe_itens"
                                           SET "produto_id" = :pid, "fator" = '1',
                                               "valor_normalizado" = CAST("valor_unitario" AS FLOAT)
                                         WHERE "cnpj_emitente" = :ce AND "nfe_cprod" = :cp
                                    """), {"pid": _prod_id, "ce": _ign_row["cnpj_emitente"], "cp": _ign_row["nfe_cprod"]})
                                st.session_state.pop("reativando_idx", None)
                                st.success("Mapeamento salvo e aplicado retroativamente.")
                                st.cache_data.clear()
                                st.rerun()
                        with _rb2:
                            if st.button("↩️ Só reativar (sem mapear)", key=f"reativ_semmap_{_item_idx}",
                                         use_container_width=True):
                                _df_map_ig = ler_df("nfe_mapeamento")
                                _ex_ig = _df_map_ig[
                                    (_df_map_ig["fornecedor_id"].astype(str) == str(_ign_row["cnpj_emitente"])) &
                                    (_df_map_ig["nfe_cprod"].astype(str) == str(_ign_row["nfe_cprod"]))
                                ]
                                if not _ex_ig.empty:
                                    atualizar_linha("nfe_mapeamento", str(_ex_ig.iloc[0]["id"]),
                                                    {"produto_id": "", "fator": "1"})
                                with get_engine().begin() as _conn_ig:
                                    _conn_ig.execute(_sql("""
                                        UPDATE "nfe_itens"
                                           SET "produto_id" = NULL, "valor_normalizado" = NULL
                                         WHERE "cnpj_emitente" = :ce AND "nfe_cprod" = :cp
                                    """), {"ce": _ign_row["cnpj_emitente"], "cp": _ign_row["nfe_cprod"]})
                                st.session_state.pop("reativando_idx", None)
                                st.cache_data.clear()
                                st.rerun()
                        with st.expander("➕ Cadastrar novo produto"):
                            form_novo_produto(f"abc_reativ_{_item_idx}")


# ─────────────────────────────────────────────────────────────────────────────
# ABA 3 — CURVA ABC
# ─────────────────────────────────────────────────────────────────────────────
with aba_abc:
    st.subheader("Curva ABC de Compras")

    df_nfe = _df_nfe_itens()
    if df_nfe.empty:
        st.info("Nenhuma nota importada ainda.")
        st.stop()

    df_map = df_nfe[~df_nfe["produto_id"].astype(str).str.strip().isin(["", "nan", "IGNORAR"])].copy()
    if df_map.empty:
        st.warning("Nenhum produto mapeado ainda. Faça o mapeamento primeiro.")
        st.stop()

    # Filtros
    hoteis_disp = ["Todos"] + sorted(df_map["hotel"].dropna().unique().tolist())
    col1, col2, col3 = st.columns(3)
    with col1:
        hotel_sel = st.selectbox("Hotel", hoteis_disp)
    with col2:
        data_min = pd.to_datetime(df_map["data_emissao"], errors="coerce").min()
        data_max = pd.to_datetime(df_map["data_emissao"], errors="coerce").max()
        if pd.isna(data_min): data_min = datetime.date.today() - datetime.timedelta(days=180)
        if pd.isna(data_max): data_max = datetime.date.today()
        dt_ini = st.date_input("De", value=data_min.date() if hasattr(data_min, "date") else data_min)
    with col3:
        dt_fim = st.date_input("Até", value=data_max.date() if hasattr(data_max, "date") else data_max)

    df_f = df_map.copy()
    if hotel_sel != "Todos":
        df_f = df_f[df_f["hotel"] == hotel_sel]
    df_f["data_emissao"] = pd.to_datetime(df_f["data_emissao"], errors="coerce")
    df_f = df_f[(df_f["data_emissao"].dt.date >= dt_ini) & (df_f["data_emissao"].dt.date <= dt_fim)]

    if df_f.empty:
        st.info("Nenhum dado para o filtro selecionado.")
        st.stop()

    # Busca nomes dos produtos
    df_prods = ler_df("produtos")
    id_nome  = {str(r["id"]): str(r["descricao"]) for _, r in df_prods.iterrows()}

    df_f["produto_nome"] = df_f["produto_id"].astype(str).map(id_nome).fillna("Desconhecido")
    abc = (df_f.groupby(["produto_id", "produto_nome"], as_index=False)["valor_total"]
              .sum().sort_values("valor_total", ascending=False))
    abc["pct"]    = abc["valor_total"] / abc["valor_total"].sum() * 100
    abc["pct_ac"] = abc["pct"].cumsum()
    abc["Classe"] = abc["pct_ac"].apply(lambda x: "A" if x <= 80 else ("B" if x <= 95 else "C"))

    total_geral = abc["valor_total"].sum()
    col_a, col_b, col_c, col_d = st.columns(4)
    col_a.metric("Total comprado", f"R$ {total_geral:,.2f}")
    col_b.metric("Itens Classe A", len(abc[abc["Classe"] == "A"]))
    col_c.metric("Itens Classe B", len(abc[abc["Classe"] == "B"]))
    col_d.metric("Itens Classe C", len(abc[abc["Classe"] == "C"]))

    cores = {"A": "#ef4444", "B": "#f97316", "C": "#22c55e"}
    fig = px.bar(abc, x="produto_nome", y="valor_total", color="Classe",
                 color_discrete_map=cores, text_auto=".2s",
                 labels={"produto_nome": "Produto", "valor_total": "Valor Total (R$)", "Classe": "Classe"},
                 title="Curva ABC — Valor total por produto")
    fig.update_layout(xaxis_tickangle=-45, height=450)
    st.plotly_chart(fig, use_container_width=True)

    abc["valor_total"] = abc["valor_total"].apply(lambda x: f"R$ {x:,.2f}")
    abc["pct"]  = abc["pct"].apply(lambda x: f"{x:.1f}%")
    abc["pct_ac"] = abc["pct_ac"].apply(lambda x: f"{x:.1f}%")
    st.dataframe(abc[["Classe", "produto_nome", "valor_total", "pct", "pct_ac"]]
                 .rename(columns={"produto_nome": "Produto", "valor_total": "Total",
                                  "pct": "% do total", "pct_ac": "% acumulado"}),
                 use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# ABA 4 — EVOLUÇÃO DE PREÇOS
# ─────────────────────────────────────────────────────────────────────────────
with aba_precos:
    st.subheader("Evolução de Preço por Produto")

    df_nfe = _df_nfe_itens()
    df_map = df_nfe[~df_nfe["produto_id"].astype(str).str.strip().isin(["", "nan", "IGNORAR"])].copy()
    if df_map.empty:
        st.info("Nenhum produto mapeado ainda.")
        st.stop()

    df_prods = ler_df("produtos")
    id_nome  = {str(r["id"]): str(r["descricao"]) for _, r in df_prods.iterrows()}
    df_map["produto_nome"] = df_map["produto_id"].astype(str).map(id_nome).fillna("Desconhecido")

    # Filtros
    col1, col2 = st.columns([2, 1])
    with col1:
        prods_disp  = sorted(df_map["produto_nome"].unique().tolist())
        prod_sel    = st.selectbox("Produto", prods_disp)
    with col2:
        hotel_disp2 = ["Todos"] + sorted(df_map["hotel"].dropna().unique().tolist())
        hotel_sel2  = st.selectbox("Hotel", hotel_disp2, key="hotel_precos")

    df_p = df_map[df_map["produto_nome"] == prod_sel].copy()
    if hotel_sel2 != "Todos":
        df_p = df_p[df_p["hotel"] == hotel_sel2]

    df_p["data_emissao"] = pd.to_datetime(df_p["data_emissao"], errors="coerce")
    df_p = df_p.sort_values("data_emissao")

    if df_p.empty:
        st.info("Sem dados para esta seleção.")
        st.stop()

    fig2 = px.line(df_p, x="data_emissao", y="valor_normalizado",
                   color="nome_emitente", markers=True,
                   labels={"data_emissao": "Data", "valor_normalizado": "Preço unitário norm. (R$)",
                            "nome_emitente": "Fornecedor"},
                   title=f"Evolução de preço — {prod_sel}")
    fig2.update_layout(height=400)
    st.plotly_chart(fig2, use_container_width=True)

    # Variação
    por_forn = df_p.groupby("nome_emitente").agg(
        primeiro=("valor_normalizado", "first"),
        ultimo=("valor_normalizado", "last"),
        media=("valor_normalizado", "mean"),
        total=("valor_total", "sum"),
    ).reset_index()
    por_forn["variação %"] = ((por_forn["ultimo"] - por_forn["primeiro"]) / por_forn["primeiro"].replace(0, 1) * 100).round(1)

    st.dataframe(por_forn.rename(columns={
        "nome_emitente": "Fornecedor", "primeiro": "1º preço (R$)",
        "ultimo": "Último (R$)", "media": "Média (R$)", "total": "Total comprado (R$)"
    }).style.format({
        "1º preço (R$)": "R$ {:.4f}", "Último (R$)": "R$ {:.4f}",
        "Média (R$)": "R$ {:.4f}", "Total comprado (R$)": "R$ {:,.2f}", "variação %": "{:+.1f}%"
    }), use_container_width=True, hide_index=True)


# ─────────────────────────────────────────────────────────────────────────────
# ABA 5 — ANÁLISE IA
# ─────────────────────────────────────────────────────────────────────────────
with aba_ia:
    st.subheader("Análise de Preços com Inteligência Artificial")
    st.markdown("Selecione um ou mais produtos e receba uma análise detalhada de tendências e recomendações.")

    df_nfe = _df_nfe_itens()
    df_map = df_nfe[~df_nfe["produto_id"].astype(str).str.strip().isin(["", "nan", "IGNORAR"])].copy()
    if df_map.empty:
        st.info("Nenhum produto mapeado ainda.")
        st.stop()

    df_prods = ler_df("produtos")
    id_nome  = {str(r["id"]): str(r["descricao"]) for _, r in df_prods.iterrows()}
    df_map["produto_nome"] = df_map["produto_id"].astype(str).map(id_nome).fillna("Desconhecido")

    prods_ia = sorted(df_map["produto_nome"].unique().tolist())
    selecionados = st.multiselect("Produtos para analisar (máx. 10)", prods_ia, max_selections=10)

    if selecionados and st.button("🤖 Analisar com IA", type="primary"):
        linhas_contexto = []
        for prod in selecionados:
            df_p = df_map[df_map["produto_nome"] == prod].copy()
            df_p["data_emissao"] = pd.to_datetime(df_p["data_emissao"], errors="coerce")
            df_p = df_p.sort_values("data_emissao")
            linhas_contexto.append(f"\n### {prod}")
            for _, r in df_p.iterrows():
                linhas_contexto.append(
                    f"- {r['data_emissao'].strftime('%d/%m/%Y') if pd.notna(r['data_emissao']) else '?'} | "
                    f"Fornecedor: {r['nome_emitente']} | "
                    f"Hotel: {r['hotel']} | "
                    f"Qtd: {r['quantidade']} {r['unidade_nf']} | "
                    f"Preço unit. norm.: R$ {r['valor_normalizado']:.4f} | "
                    f"Total NF: R$ {r['valor_total']:.2f}"
                )

        contexto = "\n".join(linhas_contexto)
        prompt = (
            "Você é um especialista em análise de custos para o setor hoteleiro. "
            "Analise o histórico de compras abaixo e forneça:\n"
            "1. Tendência de preço para cada produto (subiu, caiu, estável)\n"
            "2. Variação percentual do período\n"
            "3. Comparativo entre fornecedores (qual tem melhor preço e consistência)\n"
            "4. Alertas de variações atípicas\n"
            "5. Recomendações práticas de negociação ou substituição\n\n"
            "Seja direto e objetivo. Use moeda brasileira (R$). "
            "Considere que preços normalizados já estão por unidade base.\n\n"
            f"HISTÓRICO DE COMPRAS:\n{contexto}"
        )

        with st.spinner("Analisando com IA..."):
            try:
                import anthropic
                import os
                cliente = anthropic.Anthropic(api_key=os.environ.get("ANTHROPIC_API_KEY", ""))
                resposta = cliente.messages.create(
                    model="claude-sonnet-4-5",
                    max_tokens=2048,
                    messages=[{"role": "user", "content": prompt}],
                )
                analise = resposta.content[0].text
                st.markdown("---")
                st.markdown(analise)
            except Exception as e:
                st.error(f"Erro ao chamar a IA: {e}")

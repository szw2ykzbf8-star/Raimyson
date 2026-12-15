import streamlit as st
import datetime
from modules.google_sheets import ler_df, append_linha, ler_categorias, get_next_id


def form_novo_produto(key_prefix: str) -> None:
    """
    Renderiza o formulário completo de cadastro de produto.
    Idêntico ao formulário de 01_Produtos.py — fonte única de verdade.
    Em caso de sucesso: limpa cache e faz st.rerun().
    """
    _v_key = f"_pf_v_{key_prefix}"
    if _v_key not in st.session_state:
        st.session_state[_v_key] = 0

    df_prods = ler_df("produtos")
    df_um = ler_df("unidades_medida")

    def _is_ativo(v):
        return v is True or str(v).upper() == "TRUE"

    if not df_um.empty:
        df_um_at = df_um[df_um["ativo"].apply(_is_ativo)]
        opcoes_ub = [
            f"{r['nome']} ({r['descricao']})" if r.get("descricao") else r["nome"]
            for _, r in df_um_at.iterrows()
        ]
        mapa_sigla = {
            f"{r['nome']} ({r['descricao']})" if r.get("descricao") else r["nome"]: r["nome"]
            for _, r in df_um_at.iterrows()
        }
    else:
        opcoes_ub = ["kg", "lt", "un", "mt"]
        mapa_sigla = {v: v for v in opcoes_ub}

    if not opcoes_ub:
        opcoes_ub = ["kg", "lt", "un", "mt"]
        mapa_sigla = {v: v for v in opcoes_ub}

    with st.form(f"{key_prefix}_pf_{st.session_state[_v_key]}"):
        codigo = st.text_input(
            "Código",
            placeholder="Ex: 001, AROZ-5KG, 1023",
            help="Código interno do produto. Usado para importar pedidos via relatório de estoque mínimo."
        )
        descricao = st.text_input(
            "Descrição *",
            placeholder="Ex: Arroz, Papel toalha, Detergente",
            help="Nome do produto sem incluir embalagem ou quantidade"
        )
        apresentacao = st.text_input(
            "Apresentação *",
            placeholder="Ex: Pacote 5kg, Fardo c/6 pct, Caixa 12un",
            help="Como o produto é normalmente vendido pelo fornecedor"
        )
        col1, col2 = st.columns(2)
        with col1:
            label_ub = st.selectbox(
                "Unidade base (comparação de preço) *",
                opcoes_ub,
                help="Unidade usada para normalizar e comparar preços entre fornecedores"
            )
            unidade_base = mapa_sigla.get(label_ub, label_ub)
        with col2:
            qtd_base_txt = st.text_input(
                "Qtd da unidade base por apresentação *",
                value="1",
                help="Quantas unidades-base cabem na apresentação. Ex: 5 (pacote 5kg), 30 (fardo 6x5kg), 0.75 (garrafa 750ml), 269 (embalagem 269ml)"
            )
            try:
                qtd_base = float(qtd_base_txt.replace(",", "."))
                if qtd_base <= 0:
                    raise ValueError
                _qtd_ok = True
            except ValueError:
                qtd_base = None
                _qtd_ok = False
        observacao = st.text_input(
            "Observação",
            placeholder="Ex: Perecível. Preferir marca X.",
            help="Informação extra visível apenas internamente"
        )
        categoria = st.selectbox(
            "Categoria",
            [""] + ler_categorias(),
            help="Categoria do produto para organização das solicitações"
        )
        compra_direta = st.checkbox(
            "Compra Direta (não cotacionar)",
            value=False,
            help="Marque se este produto é comprado diretamente sem passar por cotação. Será listado em Ordem de Compra na aba Compra Direta.",
        )
        salvar = st.form_submit_button("✅ Cadastrar Produto", use_container_width=True)

    if salvar:
        if not descricao.strip() or not apresentacao.strip():
            st.error("Descrição e apresentação são obrigatórias.")
        elif not _qtd_ok:
            st.error("Qtd base inválida. Use número maior que zero (ex: 5, 0.75, 269).")
        elif not df_prods.empty and (
            (df_prods["descricao"].str.strip().str.lower() == descricao.strip().lower()) &
            (df_prods["apresentacao"].str.strip().str.lower() == apresentacao.strip().lower())
        ).any():
            st.error(
                f"Já existe um produto com descrição '{descricao.strip()}' e apresentação '{apresentacao.strip()}'. "
                "Verifique a lista de produtos antes de cadastrar novamente."
            )
        else:
            novo_id = get_next_id("produtos")
            append_linha("produtos", [
                novo_id,
                descricao.strip(),
                apresentacao.strip(),
                unidade_base,
                qtd_base,
                observacao.strip(),
                "True",
                datetime.date.today().isoformat(),
                codigo.strip(),
                str(compra_direta),
                categoria,
            ])
            st.toast(f"✅ Produto '{descricao.strip()}' cadastrado com sucesso!")
            st.session_state[_v_key] += 1
            st.session_state["force_refresh_produtos"] = True
            st.cache_data.clear()
            st.rerun()

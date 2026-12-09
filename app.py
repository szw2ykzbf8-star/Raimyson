import streamlit as st

st.set_page_config(
    page_title="H Hotéis — Compras",
    page_icon="🏨",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Public quotation form (token-based, no auth required) ────────────────────
_token = st.query_params.get("token", "")
if _token:
    from modules.cotacao_publica import mostrar_pagina_publica
    mostrar_pagina_publica(_token)
    st.stop()

import os as _os

# ── First-run migration (PostgreSQL empty → import from Google Sheets) ────────
if _os.environ.get("DATABASE_URL"):
    _show_migration = False
    _migration_error = None
    try:
        from modules.database import ler_df as _ler_pg
        _df_users = _ler_pg("usuarios")
        if _df_users.empty:
            _show_migration = True
    except Exception as _e:
        _show_migration = True
        _migration_error = str(_e)

    if _show_migration:
        st.title("🔧 Configuração inicial")
        if _migration_error:
            st.error(f"Erro ao conectar no banco: {_migration_error}")
        else:
            st.warning(
                "O banco de dados PostgreSQL está vazio. "
                "Clique abaixo para importar os dados do Google Sheets."
            )
        if st.button("▶️ Migrar dados do Google Sheets → PostgreSQL", type="primary"):
            from modules.google_sheets import migrar_sheets_para_pg
            with st.spinner("Migrando… aguarde."):
                resultado = migrar_sheets_para_pg()
            erros = {k: v for k, v in resultado.items() if isinstance(v, str)}
            ok = {k: v for k, v in resultado.items() if not isinstance(v, str)}
            st.success(f"✅ Migração concluída! {len(ok)} tabelas importadas.")
            if erros:
                for k, e in erros.items():
                    st.caption(f"• {k}: {e}")
            st.cache_data.clear()
            st.rerun()
        st.stop()

from modules.auth import criar_admin_inicial, login_page, pagina_trocar_senha

try:
    criar_admin_inicial()
except Exception:
    pass

usuario = st.session_state.get("usuario")

# ── Auth gate ────────────────────────────────────────────────────────────────
if usuario is None:
    pg = st.navigation([st.Page(login_page, title="Login", url_path="login")], position="hidden")
    pg.run()
    st.stop()

if usuario.get("trocar_senha") is True or str(usuario.get("trocar_senha", "")).upper() == "TRUE":
    pg = st.navigation(
        [st.Page(lambda: pagina_trocar_senha(usuario), title="Trocar Senha", url_path="trocar-senha")],
        position="hidden",
    )
    pg.run()
    st.stop()

# ── Sidebar header ───────────────────────────────────────────────────────────
st.sidebar.title("🏨 H Hotéis Compras")
st.sidebar.markdown(f"**{usuario['nome']}**  \n*{usuario['perfil'].capitalize()}*")

perfil = usuario["perfil"]

# ── Permissions ───────────────────────────────────────────────────────────────
_PAGINAS_CONFIG = {
    "pedidos":      ("pages/03_Pedidos.py",      "Solicitações",      "📋"),
    "cotacoes":     ("pages/04_Cotacoes.py",     "Cotações",          "💰"),
    "analise":      ("pages/05_Analise.py",      "Análise de Preços", "📊"),
    "ordem":        ("pages/06_Pedido_Compra.py","Ordem de Compra",   "🛒"),
    "recebimento":  ("pages/10_Recebimento.py", "Recebimento NF-e",  "📥"),
    "compra_avulsa":("pages/11_Compra_Avulsa.py","Compra Avulsa",   "🧾"),
    "produtos":     ("pages/01_Produtos.py",     "Produtos",          "📦"),
    "fornecedores": ("pages/02_Fornecedores.py", "Fornecedores",      "🏭"),
    "relatorios":          ("pages/07_Relatorios.py",          "Relatórios",             "📈"),
    "comparativo_pedidos": ("pages/14_Comparativo_Pedidos.py", "Comparativo de Pedidos", "📋"),
    "curva_abc":           ("pages/15_Curva_ABC.py",           "Curva ABC",              "📊"),
    "configuracoes":       ("pages/08_Configuracoes.py",       "Configurações",          "⚙️"),
    "admin_sistema":       ("pages/13_Admin.py",               "Administração",          "🔧"),
}
_PERFIL_PADRAO = {
    "admin":     ["pedidos","cotacoes","analise","ordem","recebimento","compra_avulsa","produtos","fornecedores","relatorios","comparativo_pedidos","curva_abc","configuracoes","admin_sistema"],
    "comprador": ["pedidos","cotacoes","analise","ordem","recebimento","compra_avulsa","produtos","fornecedores","relatorios","comparativo_pedidos","curva_abc"],
    "digitador": ["pedidos","comparativo_pedidos"],
}

permissoes_str = str(usuario.get("permissoes", "") or "").strip()
if permissoes_str:
    permissoes = set(p.strip() for p in permissoes_str.split(",") if p.strip())
else:
    permissoes = set(_PERFIL_PADRAO.get(perfil, ["pedidos"]))

# configuracoes é sempre do admin e nunca de outros perfis
if perfil == "admin":
    permissoes.add("configuracoes")
else:
    permissoes.discard("configuracoes")
permissoes.discard("admin_sistema")


def _pg(chave):
    path, title, icon = _PAGINAS_CONFIG[chave]
    return st.Page(path, title=title, icon=icon)


# ── Pages ────────────────────────────────────────────────────────────────────
dashboard   = st.Page("pages/00_Dashboard.py",   title="Dashboard",     icon="🏠", default=True)
minha_senha = st.Page("pages/09_Minha_Senha.py", title="Alterar Senha", icon="🔐")
ajuda       = st.Page("pages/12_Ajuda.py",        title="Central de Ajuda", icon="📖")

nav = {"": [dashboard, minha_senha]}

fluxo = [k for k in ["pedidos","cotacoes","analise","ordem","recebimento","compra_avulsa"] if k in permissoes]
if fluxo:
    nav["Fluxo de Compras"] = [_pg(k) for k in fluxo]

cadastros = [k for k in ["produtos","fornecedores"] if k in permissoes]
if cadastros:
    nav["Cadastros"] = [_pg(k) for k in cadastros]

analises = [k for k in ["relatorios", "comparativo_pedidos", "curva_abc"] if k in permissoes]
if analises:
    nav["Análises"] = [_pg(k) for k in analises]

# IMPORTANTE: "Suporte" e "Sistema" devem ser SEMPRE os dois últimos grupos do menu,
# nesta ordem: Suporte penúltimo, Configurações/Sistema por último.
# Ao adicionar novos grupos de navegação, insira-os ANTES deste bloco.
nav["Suporte"] = [ajuda]

if "configuracoes" in permissoes or "admin_sistema" in permissoes:
    sistema = []
    if "configuracoes" in permissoes:
        sistema.append(_pg("configuracoes"))
        sistema.append(st.Page("pages/99_Recovery.py", title="Recuperação de Dados", icon="🔧"))
    if "admin_sistema" in permissoes:
        sistema.append(_pg("admin_sistema"))
    nav["Sistema"] = sistema

pg = st.navigation(nav)

st.sidebar.markdown("---")
if st.sidebar.button("Sair", use_container_width=True):
    del st.session_state["usuario"]
    st.rerun()

st.sidebar.markdown(
    "<div style='text-align:center;font-size:0.62em;color:#aaa;margin-top:10px;line-height:1.6'>"
    "Desenvolvido por <b>Raimyson Felix</b><br>"
    "para <b>Grupo H Hotéis</b><br>"
    "© 2026 · Todos os direitos reservados"
    "</div>",
    unsafe_allow_html=True,
)

pg.run()

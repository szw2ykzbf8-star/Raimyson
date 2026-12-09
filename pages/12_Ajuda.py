import streamlit as st
import streamlit.components.v1 as components
from modules.auth import requer_login

usuario = requer_login()
perfil  = usuario.get("perfil", "digitador")

_PERFIL_PADRAO = {
    "admin":     {"pedidos","cotacoes","analise","ordem","recebimento","compra_avulsa","produtos","fornecedores","relatorios","configuracoes","comparativo_pedidos","curva_abc"},
    "comprador": {"pedidos","cotacoes","analise","ordem","recebimento","compra_avulsa","produtos","fornecedores","relatorios","comparativo_pedidos","curva_abc"},
    "digitador": {"pedidos","comparativo_pedidos"},
}
_perm_str = str(usuario.get("permissoes", "") or "").strip()
perm = {p.strip() for p in _perm_str.split(",") if p.strip()} if _perm_str else set(_PERFIL_PADRAO.get(perfil, {"pedidos"}))
if perfil == "admin":
    perm.add("configuracoes")
else:
    perm.discard("configuracoes")

st.title("📖 Central de Ajuda")
st.markdown(
    "Bem-vindo à **Central de Ajuda** do Sistema de Compras H Hotéis. "
    "Aqui você encontra orientações detalhadas sobre cada módulo, além de "
    "fluxogramas visuais com o passo a passo de cada processo."
)
st.markdown("---")


# ── Gerador de fluxograma SVG vertical ───────────────────────────────────────
def _svg_flow(steps, w=560):
    """
    Gera HTML com SVG de fluxograma vertical.
    Retorna (html_str, altura_px).

    steps: lista de dicts
      t    : "s" = oval início  |  "e" = oval fim
             "p" = retângulo processo  |  "d" = losango decisão
      text : texto da forma
      yes  : (apenas "d") rótulo da seta Sim (padrão "Sim")
      no   : (apenas "d") texto da caixa lateral Não, use | para quebrar linhas
    """
    cx = w // 2
    OW, OH  = 180, 46    # oval
    RW, RH  = 280, 54    # retângulo processo
    DW      = 240        # losango largura
    DH_MIN  = 64         # losango altura mínima
    NW      = 138        # caixa "Não" largura
    NLH     = 15         # altura de linha dentro da caixa Não
    NP      = 10         # padding vertical da caixa Não
    AR      = 30         # comprimento da seta vertical
    GAP     = 6

    CS = "#27AE60"   # verde   — início
    CE = "#C0392B"   # vermelho — fim
    CP = "#2980B9"   # azul    — processo
    CD = "#E67E22"   # laranja  — decisão
    CN = "#7F8C8D"   # cinza   — caixa Não
    CA = "#444444"   # setas

    def _wrap(s, mw):
        words = str(s).split()
        lines, cur = [], ""
        for ww in words:
            test = (cur + " " + ww).strip()
            if len(test) <= mw:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = ww
        if cur:
            lines.append(cur)
        return lines or [str(s)]

    def _txt(x, y, s, fs=12, col="#fff", mw=26):
        lines = _wrap(s, mw)
        lh = fs + 4
        sy = y - (len(lines) - 1) * lh / 2
        out = [
            f'<text text-anchor="middle" font-family="Arial,sans-serif"'
            f' font-size="{fs}" fill="{col}" font-weight="bold">'
        ]
        for i, ln in enumerate(lines):
            out.append(f'<tspan x="{x}" y="{sy + i * lh}">{ln}</tspan>')
        out.append("</text>")
        return "".join(out)

    parts = [
        '<defs><marker id="ah" markerWidth="9" markerHeight="7"'
        ' refX="8" refY="3.5" orient="auto">'
        f'<polygon points="0 0,9 3.5,0 7" fill="{CA}"/>'
        '</marker></defs>'
    ]

    y = 18
    for i, step in enumerate(steps):
        t = step["t"]
        is_last = (i == len(steps) - 1)

        if t in ("s", "e"):
            col = CS if t == "s" else CE
            cy  = y + OH // 2
            parts.append(f'<ellipse cx="{cx}" cy="{cy}" rx="{OW//2}" ry="{OH//2}" fill="{col}"/>')
            parts.append(_txt(cx, cy, step["text"], 13))
            bot = y + OH

        elif t == "p":
            parts.append(
                f'<rect x="{cx - RW//2}" y="{y}" width="{RW}"'
                f' height="{RH}" rx="9" fill="{CP}"/>'
            )
            parts.append(_txt(cx, y + RH // 2, step["text"]))
            bot = y + RH

        elif t == "d":
            # Altura dinâmica: garante que o texto caiba no losango
            d_lines = _wrap(step["text"], mw=22)
            DH = max(DH_MIN, len(d_lines) * 16 + 24)

            my  = y + DH // 2
            pts = f"{cx},{y} {cx+DW//2},{my} {cx},{y+DH} {cx-DW//2},{my}"
            parts.append(f'<polygon points="{pts}" fill="{CD}"/>')
            parts.append(_txt(cx, my, step["text"], 11, mw=22))
            bot = y + DH

            no_txt = step.get("no", "")
            if no_txt:
                no_lines = [ln.strip() for ln in no_txt.split("|")]
                NH  = len(no_lines) * NLH + NP * 2
                NX  = cx + DW // 2 + 18
                NY  = my - NH // 2

                # seta tracejada do losango até a caixa
                parts.append(
                    f'<line x1="{cx+DW//2}" y1="{my}" x2="{NX}" y2="{my}"'
                    f' stroke="{CA}" stroke-width="1.5" stroke-dasharray="4,2"'
                    f' marker-end="url(#ah)"/>'
                )
                # caixa cinza
                parts.append(
                    f'<rect x="{NX}" y="{NY}" width="{NW}" height="{NH}"'
                    f' rx="8" fill="{CN}"/>'
                )
                # texto dentro da caixa
                for li, ln in enumerate(no_lines):
                    ty = NY + NP + (li + 0.72) * NLH
                    parts.append(
                        f'<text x="{NX + NW//2}" y="{ty}" text-anchor="middle"'
                        f' font-size="10" fill="#fff" font-family="Arial,sans-serif"'
                        f' font-weight="bold">{ln}</text>'
                    )
        else:
            bot = y

        if not is_last:
            if t == "d":
                yes_lbl = step.get("yes", "Sim")
                parts.append(
                    f'<text x="{cx+6}" y="{bot+15}" font-size="10"'
                    f' fill="#555" font-family="Arial" font-weight="bold">{yes_lbl}</text>'
                )
            parts.append(
                f'<line x1="{cx}" y1="{bot}" x2="{cx}" y2="{bot+AR-5}"'
                f' stroke="{CA}" stroke-width="2" marker-end="url(#ah)"/>'
            )
            y = bot + AR + GAP
        else:
            y = bot + 22

    svg  = f'<svg width="{w}" height="{y}" xmlns="http://www.w3.org/2000/svg">{"".join(parts)}</svg>'
    html = f'<div style="text-align:center;padding:6px 0">{svg}</div>'
    return html, y + 20


# ── Dados dos fluxogramas ─────────────────────────────────────────────────────
_FL_GERAL = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Cadastrar Produtos, Fornecedores e Unidades Hoteleiras"},
    {"t":"p","text":"Digitador cria Solicitação de Compra"},
    {"t":"p","text":"Comprador bloqueia os pedidos e vincula à Cotação"},
    {"t":"p","text":"Criar Cotação e enviar links para os Fornecedores"},
    {"t":"d","text":"Fornecedor respondeu?","yes":"Sim","no":"Não → aguardar|ou fechar prazo"},
    {"t":"p","text":"Fechar prazo → status Em Compra"},
    {"t":"p","text":"Analisar Preços e selecionar Fornecedor por produto"},
    {"t":"p","text":"Gerar Pedido de Compra"},
    {"t":"p","text":"Baixar PDF e enviar ao Fornecedor"},
    {"t":"p","text":"Marcar pedido como Enviado"},
    {"t":"p","text":"Receber a mercadoria e importar NF-e (XML)"},
    {"t":"e","text":"Fim"},
]

_FL_PEDIDOS = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Solicitações de Compra no menu"},
    {"t":"p","text":"Aba: Nova Solicitação"},
    {"t":"p","text":"Selecionar a Unidade Hoteleira"},
    {"t":"p","text":"Informar a quantidade de cada produto necessário"},
    {"t":"d","text":"Algum produto com quantidade maior que zero?","yes":"Sim","no":"Não → revisar|as quantidades"},
    {"t":"p","text":"Clicar em Enviar Solicitação"},
    {"t":"e","text":"Fim"},
]

_FL_COTACOES = [
    {"t":"s","text":"Início"},
    {"t":"d","text":"Há pedidos bloqueados disponíveis?","yes":"Sim","no":"Não → aguardar|solicitações"},
    {"t":"p","text":"Acessar Cotações → aba Nova Cotação"},
    {"t":"p","text":"Definir nome e prazo limite da cotação"},
    {"t":"p","text":"Selecionar os fornecedores participantes"},
    {"t":"p","text":"Clicar em Iniciar Cotação"},
    {"t":"p","text":"Copiar e enviar o link para cada fornecedor"},
    {"t":"d","text":"Todos os fornecedores responderam?","yes":"Sim","no":"Não → aguardar ou|fechar prazo"},
    {"t":"p","text":"Fechar prazo → status Em Compra"},
    {"t":"p","text":"Ir para Análise de Preços e gerar pedidos"},
    {"t":"p","text":"Em Pedido de Compra, clicar Enviado em cada fornecedor"},
    {"t":"p","text":"Cotação encerrada automaticamente"},
    {"t":"e","text":"Fim"},
]

_FL_ANALISE = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Análise de Preços"},
    {"t":"p","text":"Selecionar a cotação desejada"},
    {"t":"p","text":"Revisar a grade de preços e selecionar o fornecedor por produto"},
    {"t":"d","text":"Total atinge o pedido mínimo?","yes":"Sim","no":"Não → marcar|'Ignorar pedido|mínimo'"},
    {"t":"p","text":"Ajustar quantidades por Unidade Hoteleira se necessário"},
    {"t":"p","text":"Clicar em Comprar"},
    {"t":"p","text":"Baixar o PDF do pedido gerado"},
    {"t":"e","text":"Fim"},
]

_FL_ORDEM = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Ordem de Compra no menu"},
    {"t":"d","text":"Aba Pedidos Regulares ou Compra Direta?","yes":"Pedidos Regulares","no":"Compra Direta →|ver aba Compra Direta"},
    {"t":"p","text":"Expandir o fornecedor desejado"},
    {"t":"p","text":"Clicar em 📄 Baixar PDF (ou ⬇️ Baixar PDF (HTML))"},
    {"t":"p","text":"Enviar o PDF ao fornecedor"},
    {"t":"p","text":"Clicar em Enviado para cada fornecedor"},
    {"t":"e","text":"Fim"},
]

_FL_DIRETA = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Ordem de Compra → aba Compra Direta"},
    {"t":"d","text":"Há itens pendentes?","yes":"Sim","no":"Não → todos|já comprados"},
    {"t":"p","text":"Expandir a unidade hoteleira desejada"},
    {"t":"p","text":"Marcar o checkbox dos itens já comprados"},
    {"t":"p","text":"Clicar em Marcar selecionados como comprado"},
    {"t":"d","text":"Todos os itens e pedidos regulares concluídos?","yes":"Sim","no":"Não → aguardar|demais itens"},
    {"t":"p","text":"Cotação encerrada automaticamente"},
    {"t":"e","text":"Fim"},
]

_FL_RECEBIMENTO = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Recebimento NF-e no menu"},
    {"t":"p","text":"Fazer upload do arquivo XML da nota fiscal"},
    {"t":"d","text":"CNPJ do fornecedor está cadastrado?","yes":"Sim","no":"Não → cadastrar o|fornecedor antes|de prosseguir"},
    {"t":"p","text":"Conferir os itens e quantidades recebidos"},
    {"t":"p","text":"Salvar o registro de recebimento"},
    {"t":"e","text":"Fim"},
]

_FL_AVULSA = [
    {"t":"s","text":"Início"},
    {"t":"p","text":"Acessar Compra Avulsa no menu"},
    {"t":"p","text":"Fazer upload do arquivo XML da NF-e"},
    {"t":"p","text":"Revisar os itens importados da nota"},
    {"t":"p","text":"Salvar o registro"},
    {"t":"e","text":"Fim"},
]


# ── Tabs ──────────────────────────────────────────────────────────────────────
tabs_nomes = ["🗺️ Visão Geral"]
if "pedidos"       in perm: tabs_nomes.append("📋 Solicitações")
if "cotacoes"      in perm: tabs_nomes.append("💰 Cotações")
if "analise"       in perm: tabs_nomes.append("📊 Análise de Preços")
if "ordem"         in perm: tabs_nomes.append("🛒 Ordem de Compra")
if "recebimento"   in perm: tabs_nomes.append("📥 Recebimento")
if "compra_avulsa" in perm: tabs_nomes.append("🧾 Compra Avulsa")
if "produtos" in perm or "fornecedores" in perm: tabs_nomes.append("📦 Cadastros")
if "relatorios"           in perm: tabs_nomes.append("📈 Relatórios")
if "comparativo_pedidos"  in perm: tabs_nomes.append("📋 Comparativo de Pedidos")
if "curva_abc"            in perm: tabs_nomes.append("📊 Curva ABC")
if "configuracoes"        in perm: tabs_nomes.append("⚙️ Configurações")
tabs_nomes.append("🔑 Minha Conta")

tabs = st.tabs(tabs_nomes)
ti = {nome: obj for nome, obj in zip(tabs_nomes, tabs)}


# ══════════════════════════════════════════════════════════════════════════════
# VISÃO GERAL
# ══════════════════════════════════════════════════════════════════════════════
with ti["🗺️ Visão Geral"]:
    st.subheader("Como o sistema funciona")
    st.markdown(
        "O sistema segue um ciclo completo de compras: desde o registro da necessidade por cada "
        "unidade hoteleira até o recebimento da mercadoria com importação da nota fiscal. "
        "O fluxograma abaixo mostra todas as etapas em sequência."
    )

    _h, _ht = _svg_flow(_FL_GERAL)
    components.html(_h, height=_ht, scrolling=False)

    st.markdown("---")
    st.subheader("Perfis de acesso")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**Digitador**")
        st.markdown(
            "Acesso restrito ao módulo de **Solicitações de Compra**. "
            "Responsável por registrar o que cada unidade hoteleira precisa comprar. "
            "Não visualiza preços, fornecedores ou cotações."
        )
    with col2:
        st.markdown("**Comprador**")
        st.markdown(
            "Acesso completo ao ciclo de compras: solicitações, cotações, análise de preços, "
            "ordem de compra, recebimento, compra avulsa, cadastro de produtos e fornecedores, "
            "e relatórios."
        )
    with col3:
        st.markdown("**Administrador**")
        st.markdown(
            "Tudo que o comprador acessa, mais o módulo de **Configurações** — onde é possível "
            "gerenciar unidades hoteleiras, unidades de medida, categorias de produtos, usuários e realizar "
            "backup dos dados. Também é o único perfil que pode **excluir cotações**."
        )

    st.markdown("---")
    st.info(
        "💡 **Dica:** As abas desta Central de Ajuda exibem apenas os módulos que o seu "
        "perfil tem permissão para acessar."
    )


# ══════════════════════════════════════════════════════════════════════════════
# SOLICITAÇÕES
# ══════════════════════════════════════════════════════════════════════════════
if "📋 Solicitações" in ti:
    with ti["📋 Solicitações"]:
        st.subheader("Solicitações de Compra")
        st.markdown(
            "Este módulo é o ponto de partida do processo. É aqui que cada unidade hoteleira "
            "registra os produtos que precisa comprar antes que uma cotação seja gerada. "
            "O responsável informa apenas as quantidades — a escolha de fornecedor e preços "
            "é feita pelo comprador nas etapas seguintes."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_PEDIDOS)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como criar uma nova solicitação"):
            st.markdown("""
1. Acesse **Solicitações de Compra** no menu lateral.
2. Clique na aba **Nova Solicitação**.
3. Selecione a **Unidade Hoteleira** responsável pelo pedido.
4. Informe a **quantidade desejada** de cada produto por categoria. Produtos que não são necessários devem permanecer com quantidade zero.
5. Use o botão **💾 Salvar rascunho** ao final de cada categoria para guardar o progresso sem enviar — útil para preencher com calma e sem perder o que já foi digitado.
6. Clique em **Enviar Solicitação** quando terminar de preencher tudo.

> A solicitação ficará com status **Aberta** até ser vinculada a uma cotação pelo comprador.
            """)

        with st.expander("📌 Como importar solicitações por planilha Excel"):
            st.markdown("""
Útil para preencher os pedidos de todos os estabelecimentos de uma vez, fora do sistema, e importar com um clique.

1. Acesse **Solicitações de Compra** → aba **📥 Importar Planilha**.
2. Clique em **⬇️ Baixar modelo Excel** para obter a planilha com todos os produtos ativos e uma coluna por estabelecimento. Os produtos são agrupados por **categoria** para facilitar o preenchimento.
3. Preencha as quantidades na planilha (deixe em branco o que não precisa). **Não edite as linhas de cabeçalho de categoria** — elas são ignoradas automaticamente na importação.
4. Salve o arquivo e faça o upload na mesma tela.
5. O sistema exibe uma **prévia** por estabelecimento — confira e clique em **✅ Confirmar e criar solicitações**.
6. Uma solicitação separada é criada para cada estabelecimento que tiver ao menos um produto com quantidade.
7. Após a importação bem-sucedida, uma mensagem de confirmação é exibida. Clique em **📥 Importar outra planilha** para fazer um novo upload.

> Produtos da planilha que não existirem no cadastro do sistema são ignorados e listados em aviso.
            """)

        with st.expander("📌 Como visualizar solicitações em andamento"):
            st.markdown("""
1. Acesse **Solicitações de Compra** no menu lateral.
2. Clique na aba **Solicitações Abertas**.
3. Todas as solicitações ainda não vinculadas a uma cotação serão exibidas, agrupadas por unidade.

> Solicitações já vinculadas a cotações não aparecem mais como abertas.
            """)

        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- É possível **editar** uma solicitação ainda aberta clicando em **✏️ Editar** na aba Solicitações Abertas. O botão aparece apenas para quem criou a solicitação ou para o perfil Administrador.
- Após a solicitação ser **bloqueada (consolidada)** pelo comprador ela não pode mais ser alterada. Se houver algum erro, entre em contato com o comprador responsável.
- O botão **🔒 Bloquear (consolidar)** pede uma **confirmação** antes de executar — clique em "Confirmar" para concluir ou "Voltar" para cancelar.
- É possível **cancelar** uma solicitação aberta usando o botão **❌ Cancelar Solicitação** — disponível para o criador da solicitação ou para o perfil Administrador. O cancelamento também exige confirmação.
- Cada edição registra automaticamente quem editou e quando — essa informação aparece abaixo da lista de itens da solicitação.
- O botão **💾 Salvar rascunho** por categoria (aba Nova Solicitação) guarda as quantidades na sessão atual. O rascunho é limpo automaticamente após o envio bem-sucedido.
- Os produtos exibidos são apenas os que estão com cadastro **ativo**. Se um produto não aparecer na lista, verifique se ele está ativo no módulo de Produtos.
- Se você acabou de cadastrar um produto e ele não aparece na lista, clique no botão **🔄** no canto superior direito da página para forçar a atualização dos dados.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# COTAÇÕES
# ══════════════════════════════════════════════════════════════════════════════
if "💰 Cotações" in ti:
    with ti["💰 Cotações"]:
        st.subheader("Cotações")
        st.markdown(
            "Neste módulo, o comprador agrupa as solicitações abertas e envia pedidos de "
            "cotação para os fornecedores. Cada fornecedor recebe um link exclusivo e "
            "preenche os preços sem precisar de login no sistema."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_COTACOES)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como criar uma cotação"):
            st.markdown("""
1. Acesse **Cotações** no menu lateral.
2. Clique na aba **Nova Cotação**.
3. Defina o **nome** da cotação para identificá-la (ex.: *Semana 40 — Alimentos*).
4. Defina a **data e hora limite** para os fornecedores responderem.
5. Selecione os **fornecedores** que serão convidados.
6. Clique em **Iniciar Cotação**.
7. O sistema exibirá um link exclusivo para cada fornecedor:
   - Copie o link diretamente para colar onde quiser.
   - Use o botão **📲 Copiar msg** ao lado de cada link para copiar uma mensagem pré-formatada para WhatsApp com o link já incluído — é só colar no chat do fornecedor.

> Após a criação, os pedidos das solicitações bloqueadas ficam vinculados à cotação. Itens de **Compra Direta** já ficam disponíveis imediatamente na aba Compra Direta de Ordem de Compra.
            """)

        with st.expander("📌 Como acompanhar as respostas"):
            st.markdown("""
- Na aba **Em Andamento**, cada cotação aberta exibe quantos fornecedores já responderam.
- Para cada fornecedor é mostrado um ícone ✅ (respondeu) ou ⏳ (pendente), além do link para reenvio e o botão **📲 Copiar msg** para reenviar a mensagem de WhatsApp.
- Para permitir que um fornecedor **corrija** sua resposta, clique em **🔓 Liberar** — isso apaga a resposta atual e libera o preenchimento novamente.
- Se a cotação foi criada antes da funcionalidade de Compra Direta, o botão **🛒 Registrar itens de Compra Direta** aparecerá dentro da cotação. Clique nele para registrar os itens de compra direta correspondentes aos pedidos dessa cotação.
            """)

        with st.expander("📌 Backup e recuperação do formulário do fornecedor"):
            st.markdown("""
O formulário de cotação possui dois mecanismos para evitar perda de dados por instabilidade de internet:

**Autosave automático (servidor)**
- O sistema salva o rascunho no banco de dados a cada 30 segundos enquanto o fornecedor preenche o formulário.
- Se a conexão cair e o fornecedor reabrir o mesmo link, o formulário é restaurado automaticamente com os dados salvos, exibindo uma mensagem "📂 Rascunho restaurado (DD/MM às HH:MM)".
- O rascunho é excluído automaticamente após o envio bem-sucedido.

**Arquivo de backup manual (.cotbkp)**
- O botão **💾 Salvar rascunho** no final do formulário gera um arquivo `.cotbkp` com os dados preenchidos até aquele momento.
- O fornecedor pode baixar esse arquivo e enviá-lo ao comprador por e-mail ou WhatsApp caso não consiga enviar pela página.
- O arquivo é criptografado e vinculado ao token daquele fornecedor — não pode ser usado para outras cotações.

**Importar backup (Administrador / Comprador)**
1. Acesse **Cotações** → aba **Em Andamento**.
2. Abra a cotação desejada (ainda com status **Aberta**).
3. Na seção **📥 Importar backup de fornecedor**, carregue o arquivo `.cotbkp` recebido.
4. O sistema exibirá um resumo dos itens contidos no arquivo.
5. Clique em **✅ Importar esta cotação** e confirme — os dados serão registrados como resposta daquele fornecedor.

> Importe antes de fechar o prazo e ir para a Análise de Preços. Se já existia uma resposta desse fornecedor, ela será **substituída** pela do arquivo — o sistema avisa antes de confirmar.
            """)

        with st.expander("📌 Como alterar o prazo ou avançar o ciclo da cotação"):
            st.markdown("""
Uma cotação passa por três status ao longo do ciclo:

| Status | Significado |
|--------|-------------|
| 🟢 **Aberta** | Fornecedores ainda podem preencher os preços |
| 🔵 **Em Compra** | Prazo fechado; análise e geração de pedidos em andamento |
| ✅ **Encerrada** | Todos os pedidos enviados; cotação finalizada |

- **Alterar prazo:** dentro de uma cotação Aberta, use o formulário de alteração de prazo e clique em **Salvar prazo**.
- **Fechar prazo:** clique em **🔒 Fechar prazo** para impedir novas respostas e avançar para *Em Compra*. Faça isso antes de ir para Análise de Preços.
- **Encerramento automático:** quando todos os pedidos de compra estiverem marcados como **Enviado** e todos os itens de **Compra Direta** estiverem marcados como **comprado**, o sistema encerra a cotação automaticamente.
- **Reabrir:** na aba **Encerradas**, clique em **Reabrir cotação** para permitir novas respostas dos fornecedores.
- **Excluir** *(somente Administrador)*: na aba **Encerradas**, clique em **🗑️ Excluir** e confirme. Isso apaga a cotação, todos os links e todas as respostas vinculadas. **Esta ação não pode ser desfeita.**
            """)

        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- Sempre nomeie a cotação de forma descritiva — o nome aparece no PDF do pedido e facilita a identificação posterior.
- Os links gerados são de uso exclusivo de cada fornecedor. Não compartilhe o link de um fornecedor com outro.
- Uma cotação sem nenhuma resposta registrada não aparecerá na tela de Análise de Preços.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# ANÁLISE DE PREÇOS
# ══════════════════════════════════════════════════════════════════════════════
if "📊 Análise de Preços" in ti:
    with ti["📊 Análise de Preços"]:
        st.subheader("Análise de Preços")
        st.markdown(
            "Após o prazo de resposta dos fornecedores, o comprador acessa este módulo para "
            "comparar preços, selecionar o fornecedor vencedor por produto e gerar os pedidos "
            "de compra. É aqui que o processo de cotação se converte em um pedido formal."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_ANALISE)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como analisar os preços e selecionar fornecedores"):
            st.markdown("""
1. Acesse **Análise de Preços** no menu lateral.
2. Selecione a **cotação** desejada no seletor no topo da página.
3. A grade exibe os produtos nas linhas e os fornecedores nas colunas.
4. O sistema destaca automaticamente o **menor preço** de cada produto.
5. Para selecionar um fornecedor diferente do menor preço, clique em **Selecionar** na coluna desejada.
6. Utilize o botão **Selecionar melhores preços** para marcar automaticamente o fornecedor mais barato em todos os produtos de uma vez.
            """)

        with st.expander("📌 Como ajustar quantidades por hotel"):
            st.markdown("""
- Na linha de **Totais** ao final da tabela, clique no valor de um fornecedor para abrir o painel de ajuste de quantidades.
- Cada produto é exibido com seu nome e, ao lado, um campo de quantidade para cada unidade hoteleira. Altere os valores conforme necessário.
- Os **subtotais por unidade** são atualizados automaticamente com indicação colorida: verde se atinge o pedido mínimo, amarelo se não atinge.
- Clique em **💾 Salvar quantidades** para confirmar as alterações.
- Para ver a distribuição de uma quantidade por hotel sem editar, clique no número de quantidade na coluna do produto.

> Após gerar a compra, as quantidades ficam bloqueadas. Para alterar, é necessário liberar a compra (veja abaixo).
            """)

        with st.expander("⚠️ Itens sem proposta de nenhum fornecedor"):
            st.markdown("""
Se um produto foi solicitado mas **todos os fornecedores** selecionaram *Não possui* ou *Não trabalha*, ele aparece na tabela normalmente, porém:
- Todas as colunas de fornecedor mostram **Não possui**.
- O nome do produto exibe o aviso **⚠️ Nenhum fornecedor cotou** em amarelo.

Isso pode ocorrer quando o produto é muito específico ou saiu de linha. Neste caso é necessário providenciar a compra por outra via (fornecedor alternativo, compra direta, etc.) — sem este alerta, o item seria completamente invisível na análise.
            """)

        with st.expander("📌 Pedido mínimo e como ignorar"):
            st.markdown("""
- Cada fornecedor pode ter um **pedido mínimo** cadastrado (valor total mínimo de compra).
- Se o total selecionado for inferior ao mínimo, um aviso amarelo aparece com o valor faltante por hotel.
- Para prosseguir assim mesmo, marque a caixa **Ignorar pedido mínimo** e o botão **Comprar** ficará disponível.
            """)
            st.warning(
                "⚠️ **Observação importante:** Ao ignorar o pedido mínimo, o sistema gerará o pedido "
                "normalmente. Porém, há grande probabilidade de o fornecedor não atender o pedido, pois "
                "o valor mínimo existe por razões operacionais e comerciais. Utilize esta opção apenas "
                "em situações excepcionais e com plena ciência do risco."
            )

        with st.expander("📌 Como gerar a compra"):
            st.markdown("""
1. Com os produtos selecionados e quantidades ajustadas, clique em **🛒 Comprar** no painel do fornecedor.
2. O sistema gera os pedidos e exibe a mensagem de confirmação.
3. Dois botões de download aparecem imediatamente:
   - **📄 Baixar PDF** — gera o PDF direto, pronto para enviar.
   - **⬇️ Baixar PDF (HTML)** — baixa um arquivo `.html`; abra no navegador e use **Ctrl+P → Salvar como PDF**.
4. O mesmo pedido também fica disponível em **Ordem de Compra** caso precise baixar novamente depois.
            """)

        with st.expander("📌 Como liberar para uma nova compra"):
            st.markdown("""
Se for necessário desfazer uma compra já gerada e refazer (por exemplo, para corrigir quantidades):

1. Clique em **🔓 Liberar para nova compra**.
2. Digite a sua **senha de acesso** no campo que aparece e clique em **Confirmar**.
3. O pedido anterior é **excluído automaticamente** do banco de dados para evitar duplicatas.
4. O botão **Comprar** retorna e o processo pode ser feito novamente.

> **Atenção:** esta ação remove o pedido anterior de forma permanente. Certifique-se de que o PDF já foi salvo antes de liberar, caso ainda precise dele.
            """)

        with st.expander("📌 Como registrar notas da compra"):
            st.markdown("""
Após fechar a compra (ou a qualquer momento), o admin ou comprador pode registrar uma **nota livre** por cotação:

1. Role a página até a seção **Resumo por Fornecedor**.
2. Clique em **📝 Notas da compra** para expandir o campo.
3. Descreva em linguagem natural os ajustes realizados — redirecionamentos entre hotéis, aumentos de quantidade por pedido mínimo, etc.
4. Clique em **💾 Salvar nota**.

A nota é **interna** — não aparece no PDF do fornecedor. Ela é utilizada pelo módulo **Comparativo de Pedidos** para explicar automaticamente as diferenças encontradas.
            """)

        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- Um produto pode ser comprado de **apenas um fornecedor por cotação** — é a seleção que define isso.
- O estado "compra gerada" é preservado mesmo que a página seja atualizada ou o cache seja limpo, pois as informações ficam salvas no banco de dados.
- A tela de Análise só exibe cotações que têm ao menos uma resposta de fornecedor registrada.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# ORDEM DE COMPRA
# ══════════════════════════════════════════════════════════════════════════════
if "🛒 Ordem de Compra" in ti:
    with ti["🛒 Ordem de Compra"]:
        st.subheader("Ordem de Compra")
        st.markdown(
            "Nesta tela ficam listados todos os pedidos gerados que ainda não foram enviados "
            "aos fornecedores. Os pedidos são agrupados por fornecedor e o comprador pode "
            "baixar o PDF, marcar como enviado ou excluir."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_ORDEM)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como baixar o pedido em PDF"):
            st.markdown("""
1. Acesse **Ordem de Compra** no menu lateral.
2. Clique no expander do fornecedor desejado para expandir o pedido.
3. Dois botões de download estão disponíveis:
   - **📄 Baixar PDF** — PDF gerado diretamente, pronto para enviar ao fornecedor.
   - **⬇️ Baixar PDF (HTML)** — baixa um arquivo `.html`; abra no navegador e use **Ctrl+P → Salvar como PDF**.
4. O PDF contém os dados de todas as unidades hoteleiras que compraram deste fornecedor nesta cotação.
            """)

        with st.expander("📌 Como marcar o pedido como enviado"):
            st.markdown("""
- Após enviar o PDF ao fornecedor, clique em **✅ Enviado**.
- Isso marca **todas as compras do grupo** (todas as unidades daquele fornecedor) como enviadas de uma vez.
- Quando o último fornecedor da cotação for marcado como enviado, a cotação é **encerrada automaticamente**.
- O pedido sai da lista de pendentes e não aparece mais nesta tela.

> Pedidos marcados como enviados podem ser consultados nos **Relatórios**.
            """)

        with st.expander("📌 Como deletar um pedido"):
            st.markdown("""
- Clique em **🗑️ Deletar pedido** para remover permanentemente o pedido e todos os seus itens do banco de dados.
- Use esta opção com cautela — a ação não pode ser desfeita.
- Se o objetivo é corrigir valores ou quantidades, utilize a opção **Liberar para nova compra** na tela de Análise de Preços.
            """)

        with st.expander("⚠️ Pontos de atenção — Pedidos Regulares"):
            st.markdown("""
- Esta aba exibe apenas pedidos **pendentes de envio**. Pedidos já marcados como enviados não aparecem aqui.
- O PDF inclui: número do pedido, nome da cotação, data, dados do comprador (unidade hoteleira), dados do fornecedor, tabela de itens com gramatura solicitada, gramatura informada, marca, observação, preço unitário, quantidade e total.
- O total geral de todas as unidades daquele fornecedor é exibido ao final do PDF.
            """)

        st.markdown("---")
        st.markdown("### 🛒 Aba: Compra Direta")
        st.markdown(
            "Produtos marcados como **Compra Direta** no cadastro não passam pelo processo de cotação — "
            "você os compra diretamente com o fornecedor de sua escolha. "
            "Esta aba lista todos esses itens pendentes por unidade hoteleira, com a quantidade solicitada, "
            "para que você possa marcá-los como comprado sem risco de esquecer algum."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_DIRETA)
        components.html(_h, height=_ht, scrolling=False)

        with st.expander("📌 Como usar a aba Compra Direta"):
            st.markdown("""
1. Acesse **Ordem de Compra** no menu lateral.
2. Clique na aba **🛒 Compra Direta**.
3. Se houver itens pendentes, eles aparecerão agrupados por **Unidade Hoteleira** com o nome da cotação correspondente.
4. Expanda a unidade desejada.
5. **Marque o checkbox** ao lado de cada item que já foi comprado.
6. Clique em **💾 Marcar selecionados como comprado**.
7. Repita para todas as unidades até que todos os itens estejam marcados.

> A cotação só será **encerrada automaticamente** quando todos os pedidos regulares estiverem marcados como *Enviado* **e** todos os itens de Compra Direta estiverem marcados como *comprado*.
            """)

        with st.expander("📌 Como marcar um produto como Compra Direta"):
            st.markdown("""
1. Acesse **Produtos** no menu lateral.
2. Localize o produto na lista e expanda-o.
3. Marque a caixa **Compra Direta** no painel de edição e clique em **💾 Salvar**.
4. Para novos produtos, marque a opção **Compra Direta (não cotacionar)** antes de cadastrar.

> Produtos marcados como Compra Direta continuam aparecendo nas solicitações — a diferença é que, ao **criar a cotação**, eles são registrados automaticamente na aba Compra Direta de Ordem de Compra para controle manual, sem aguardar o fechamento do prazo.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# RECEBIMENTO
# ══════════════════════════════════════════════════════════════════════════════
if "📥 Recebimento" in ti:
    with ti["📥 Recebimento"]:
        st.subheader("Recebimento de NF-e")
        st.markdown(
            "Este módulo permite registrar o recebimento de mercadorias através do upload "
            "do arquivo XML da nota fiscal eletrônica (NF-e). O sistema lê os dados da nota "
            "automaticamente e vincula ao fornecedor cadastrado pelo CNPJ."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_RECEBIMENTO)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como registrar um recebimento"):
            st.markdown("""
1. Acesse **Recebimento NF-e** no menu lateral.
2. Faça o upload do arquivo **XML da NF-e** recebida do fornecedor.
3. O sistema lê automaticamente os dados da nota: fornecedor, itens, quantidades e valores.
4. Confirme os itens recebidos e as quantidades.
5. Salve o registro — os dados ficam disponíveis para consulta nos Relatórios.
            """)

        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- O arquivo deve ser o **XML original da NF-e**, não o PDF impresso (DANFE).
- O sistema identifica o fornecedor automaticamente pelo CNPJ constante na nota.
- Se o CNPJ do fornecedor não estiver cadastrado no sistema, o recebimento pode não ser vinculado corretamente — cadastre o fornecedor antes de registrar o recebimento.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# COMPRA AVULSA
# ══════════════════════════════════════════════════════════════════════════════
if "🧾 Compra Avulsa" in ti:
    with ti["🧾 Compra Avulsa"]:
        st.subheader("Compra Avulsa")
        st.markdown(
            "Utilize este módulo para registrar compras realizadas **fora do processo normal** "
            "de cotação — como compras emergenciais ou de produtos adquiridos diretamente "
            "sem cotação prévia. O registro é feito pelo upload do XML da nota fiscal."
        )

        st.markdown("**Fluxo desta etapa:**")
        _h, _ht = _svg_flow(_FL_AVULSA)
        components.html(_h, height=_ht, scrolling=False)

        st.markdown("---")
        with st.expander("📌 Como registrar uma compra avulsa"):
            st.markdown("""
1. Acesse **Compra Avulsa** no menu lateral.
2. Faça o upload do arquivo **XML da NF-e** da compra realizada.
3. O sistema lê os dados da nota e exibe os itens.
4. Confirme e salve — os dados ficam registrados no histórico para consulta nos Relatórios.
            """)

        with st.expander("⚠️ Quando utilizar"):
            st.markdown("""
- Compras emergenciais realizadas diretamente com o fornecedor, sem cotação prévia.
- Compras de produtos que ainda não estão cadastrados no sistema.
- Notas de fornecedores que não participaram de cotações.

> Para compras dentro do processo normal (com cotação), utilize o fluxo completo: **Análise de Preços → Ordem de Compra → Recebimento NF-e**.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# CADASTROS
# ══════════════════════════════════════════════════════════════════════════════
if "📦 Cadastros" in ti:
    with ti["📦 Cadastros"]:
        st.subheader("Cadastros")
        st.markdown(
            "Os cadastros são a base de funcionamento do sistema. Sem produtos e fornecedores "
            "cadastrados, não é possível criar solicitações ou cotações. Mantenha os cadastros "
            "sempre atualizados para garantir o bom funcionamento de todo o processo."
        )

        if "produtos" in perm:
            st.markdown("### 📦 Produtos")
            with st.expander("📌 Como cadastrar um produto"):
                st.markdown("""
1. Acesse **Produtos** no menu lateral.
2. Clique em **Novo Produto**.
3. Preencha os campos:
   - **Descrição** — nome do produto como será exibido no sistema e nos PDFs.
   - **Código** — código interno (opcional, para identificação).
   - **Apresentação** — gramatura padrão do produto (ex.: *Pacote 500g*, *Caixa 12 un*). Esta é a gramatura solicitada que aparecerá no pedido de compra.
   - **Unidade Base** — a unidade de medida da apresentação (ex.: kg, lt, un).
   - **Observação** — informações adicionais sobre o produto (opcional, visível nas solicitações).
   - **Ativo** — mantenha marcado para que o produto apareça nas solicitações.
4. Salve o produto.
                """)
            with st.expander("⚠️ Pontos de atenção"):
                st.markdown("""
- Produtos **inativos** não aparecem na tela de Solicitações de Compra.
- A **Apresentação** é o que o fornecedor verá como referência ao cotar — descreva com clareza (ex.: *Fardo 5kg*, *Pacote 500g*).
- O campo **Gramatura Solicitada** no PDF vem diretamente deste campo de Apresentação.
- Produtos com **Compra Direta** marcado não são incluídos nos pedidos de cotação — eles aparecem na aba **Compra Direta** de Ordem de Compra para controle manual.
                """)

        if "fornecedores" in perm:
            st.markdown("### 🏭 Fornecedores")
            with st.expander("📌 Como cadastrar um fornecedor"):
                st.markdown("""
1. Acesse **Fornecedores** no menu lateral.
2. Clique em **Novo Fornecedor**.
3. Preencha os campos:
   - **Razão Social** e **Nome Fantasia** — nome oficial e nome comercial.
   - **CNPJ** — utilizado para identificação no recebimento de NF-e.
   - **Telefone / WhatsApp** — contato para envio manual dos pedidos.
   - **Pedido Mínimo (R$)** — valor mínimo de compra aceito pelo fornecedor. O sistema alertará quando o total estiver abaixo deste valor.
   - **Endereço completo** — aparece no cabeçalho do PDF do pedido.
   - **Ativo** — mantenha marcado para que o fornecedor apareça nas cotações.
4. Salve o fornecedor.
                """)
            with st.expander("⚠️ Pontos de atenção"):
                st.markdown("""
- O **CNPJ** é fundamental para o correto funcionamento do recebimento de NF-e.
- Fornecedores **inativos** não aparecem na criação de novas cotações.
- O **Pedido Mínimo** é apenas um aviso — é possível ignorá-lo na Análise de Preços, mas há grande risco de o fornecedor não atender o pedido (consulte a aba Análise de Preços para mais detalhes).
                """)


# ══════════════════════════════════════════════════════════════════════════════
# RELATÓRIOS
# ══════════════════════════════════════════════════════════════════════════════
if "📈 Relatórios" in ti:
    with ti["📈 Relatórios"]:
        st.subheader("Relatórios e Análises")
        st.markdown(
            "O módulo de Relatórios oferece visões analíticas sobre as compras realizadas, "
            "evolução de preços e desempenho dos fornecedores ao longo do tempo."
        )
        with st.expander("📌 Relatórios disponíveis"):
            st.markdown("""
O módulo está organizado em **6 abas principais**:

**1. Compras por Período**
Visão geral das compras em um intervalo de datas com filtro por unidade hoteleira. Exibe KPIs (total gasto, número de compras, ticket médio), evolução semanal em gráfico de área e volume por fornecedor.

**2. Produtos**
- *Evolução de Preços* — histórico de preços de um produto ao longo do tempo, por fornecedor (busca por nome).
- *Curva ABC* — classifica produtos por participação no gasto total: A (≤80%), B (80–95%), C (95–100%).
- *Ranking por Valor* — os N produtos com maior valor total comprado.
- *Frequência de Compra* — produtos nunca comprados, sem compra há mais de 60 dias e top 30 mais frequentes.

**3. Fornecedores**
- *Desempenho* — cotações ganhas, valor total fornecido e preço médio por fornecedor.
- *Análise de Economia* — economia potencial vs. o preço médio de mercado.
- *Comparativo de Preços* — tabela pivô comparando preços de um produto entre fornecedores.

**4. Hotéis**
- *Gasto por Hotel* — distribuição de gastos entre as unidades (pizza + linha mensal).

**5. Recebimentos**
KPIs de NF-e recebidas, status (conferido / pendente), divergências de quantidade e ordens ainda sem NF-e.

**6. Exportação**
Download das principais tabelas em formato **.xlsx** (Excel).
            """)
        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- Os relatórios são gerados com base nas compras já realizadas e marcadas como enviadas.
- O histórico de preços é registrado automaticamente a cada compra gerada.
- O **Comparativo de Preços** exige ao menos 2 caracteres na busca para exibir resultados.
- A **Curva ABC** e o **Ranking** consideram apenas itens com compra registrada.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# COMPARATIVO DE PEDIDOS
# ══════════════════════════════════════════════════════════════════════════════
if "📋 Comparativo de Pedidos" in ti:
    with ti["📋 Comparativo de Pedidos"]:
        st.subheader("Comparativo de Pedidos")
        st.markdown(
            "Este módulo permite visualizar, por cotação, a comparação entre o que foi "
            "**solicitado** pelos hotéis e o que foi **efetivamente comprado**."
        )
        with st.expander("📌 Como usar"):
            st.markdown("""
1. Selecione a cotação desejada no dropdown — as mais recentes aparecem primeiro.
2. O sistema exibe uma tabela por hotel com todas as diferenças entre pedido e compra.
3. Linhas **amarelas** indicam discrepâncias (quantidade diferente do solicitado).
4. A coluna **Observação** exibe a explicação extraída automaticamente das notas do responsável pela compra (quando disponível).

**Legenda:**
- ✅ Conforme — quantidade comprada igual à solicitada
- ⚠️ Diferença — quantidade diverge; pode ser redirecionamento entre hotéis ou ajuste por pedido mínimo
            """)
        with st.expander("📝 Notas da compra"):
            st.markdown("""
O responsável pela compra (admin ou comprador) pode registrar uma **nota livre** na tela de **Análise de Preços** → seção *📝 Notas da compra*, após fechar a compra.

Exemplo de nota:
> *"Margarina do Monte Castelo incluída no pedido do São Jorge por pedido mínimo. Nescau Gold foi para o Roma."*

O sistema usa inteligência artificial para interpretar a nota e exibir a explicação relevante ao lado de cada produto com diferença, sem precisar preencher item por item.

> A nota é interna e **não aparece** no PDF enviado ao fornecedor.
            """)
        with st.expander("⚠️ Pontos de atenção"):
            st.markdown("""
- O comparativo é **retrospectivo** — mostra os dados após o fechamento da compra.
- Itens com diferença mas **sem nota** indicam ajuste de quantidade (ex: pedido mínimo) sem redirecionamento entre hotéis.
- A função de anotação automática por IA requer a variável `ANTHROPIC_API_KEY` configurada no ambiente.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# CURVA ABC
# ══════════════════════════════════════════════════════════════════════════════
if "📊 Curva ABC" in ti:
    with ti["📊 Curva ABC"]:
        st.subheader("Curva ABC — Análise de Compras via NFe")
        st.markdown("""
O módulo **Curva ABC** analisa as compras reais dos hotéis diretamente pelas Notas Fiscais Eletrônicas (XMLs).
Os dados vêm exclusivamente das NFs — independente do fluxo de cotação do sistema.

### Como funciona
1. Você exporta os XMLs das NFs de entrada no OMIE
2. Joga os arquivos na pasta **NFe_Compras** no Google Drive (organizada por hotel)
3. Clica em **Importar XMLs** no sistema — só as notas novas são processadas
4. Os produtos aparecem para mapeamento e, depois, a Curva ABC é gerada automaticamente

### Aba Importar XMLs
- Clique em **Verificar XMLs novos no Drive** para checar o que há de novo
- O sistema compara pelo nome do arquivo (chave de 44 dígitos da SEFAZ)
- Apenas arquivos novos são baixados e processados — os já importados são ignorados
- Suporta arquivos `.xml` individuais e `.zip` com múltiplos XMLs

### Aba Mapeamento
- Produtos das NFs que ainda não foram vinculados ao cadastro aparecem aqui
- Para cada item: selecione o produto correspondente no cadastro e informe o **fator de conversão**
- **Fator de conversão**: converte a unidade da NF para a unidade base do produto
  - Ex: NF vem como "caixa com 10 unidades" → fator 10
  - Ex: NF vem como "kg" e produto é por kg → fator 1
- O mapeamento é salvo permanentemente — nas próximas importações é aplicado automaticamente

### Aba Curva ABC
- Produtos classificados por **valor total comprado** no período
- **Classe A**: 80% do valor de compra (poucos produtos, alto impacto)
- **Classe B**: 15% do valor
- **Classe C**: 5% restantes
- Filtros disponíveis: hotel, período (data inicial e final)

### Aba Evolução de Preços
- Selecione um produto para ver o histórico de preço ao longo do tempo
- O preço exibido é **normalizado** — já considera o fator de conversão
- Comparativo automático entre fornecedores com variação percentual

### Aba Análise IA
- Selecione até 10 produtos para análise automática
- A IA analisa tendências, compara fornecedores e dá recomendações de negociação
- A análise considera o histórico completo de preços normalizados

### Dicas
- Use XML (não DANFE/PDF) — o XML é o documento fiscal com todos os dados estruturados
- No OMIE, exporte **XML** (não "XML invertido")
- Organize os XMLs na pasta correta do hotel antes de importar
- Faça a importação semanalmente para manter a análise atualizada
        """)


# ══════════════════════════════════════════════════════════════════════════════
# CONFIGURAÇÕES
# ══════════════════════════════════════════════════════════════════════════════
if "⚙️ Configurações" in ti:
    with ti["⚙️ Configurações"]:
        st.subheader("Configurações")
        st.markdown(
            "Área exclusiva do perfil **Administrador**. Reúne o gerenciamento de unidades "
            "hoteleiras, unidades de medida, categorias de produtos, usuários e backup dos dados."
        )

        with st.expander("📌 Unidades Hoteleiras"):
            st.markdown("""
Cadastro de cada hotel ou unidade que faz pedidos de compra.

- **Campos:** Nome (Razão Social), Nome Fantasia, CNPJ, CEP e endereço completo.
- O Nome Fantasia é o que aparece nas telas e nos PDFs como identificação do comprador.
- O CNPJ aparece no cabeçalho "Comprador" do PDF de pedido.
- Unidades podem ser marcadas como **inativas** para que não apareçam nas solicitações.
            """)

        with st.expander("📌 Unidades de Medida"):
            st.markdown("""
Define as opções de tipo de embalagem que os fornecedores podem selecionar ao cotar.

- **Campos:** Sigla (ex.: kg, lt, un) e Nome Completo (ex.: Quilograma, Litro, Unidade).
- Somente unidades **ativas** aparecem no formulário de cotação do fornecedor.
- Adicione novas unidades conforme necessário — elas aparecem automaticamente no formulário público.
            """)

        with st.expander("📌 Usuários"):
            st.markdown("""
Gerenciamento de quem acessa o sistema.

- **Perfis disponíveis:** Digitador, Comprador, Administrador.
- Para cada usuário é possível definir **permissões individuais** — quais módulos pode acessar — independentemente do perfil base.
- Novos usuários recebem uma senha temporária e são obrigados a trocá-la no primeiro acesso.
- Usuários **inativos** não conseguem fazer login.
- **Unidades de acesso:** define a quais unidades hoteleiras o usuário tem acesso (útil para digitadores que atuam em unidades específicas).
            """)

        with st.expander("📌 Categorias"):
            st.markdown("""
Gerencia as categorias usadas para organizar os produtos nas solicitações.

- Adicione, renomeie ou exclua categorias conforme a necessidade.
- As categorias aparecem em ordem alfabética nas solicitações e no cadastro de produtos.
- Produtos sem categoria são exibidos ao final, em grupo **Sem categoria**.
            """)

        with st.expander("📌 Backup / Exportar"):
            st.markdown("""
Permite exportar os dados do sistema para backup externo ou análise.

- **Exportar para Google Sheets** — copia todos os dados do banco de dados PostgreSQL para a planilha de backup.
- **Exportar como Excel** — gera um arquivo .xlsx com todas as tabelas do sistema para guardar localmente.
- **Importar de Excel** — restaura os dados a partir de um arquivo de backup (sobrescreve os dados atuais).

> Recomenda-se realizar backups periódicos, especialmente antes de alterações em massa ou atualizações do sistema.
            """)


# ══════════════════════════════════════════════════════════════════════════════
# MINHA CONTA
# ══════════════════════════════════════════════════════════════════════════════
with ti["🔑 Minha Conta"]:
    st.subheader("Minha Conta")
    st.markdown("Configurações relacionadas à sua própria conta de acesso.")

    with st.expander("📌 Como alterar a sua senha"):
        st.markdown("""
1. Acesse **Alterar Senha** no menu lateral.
2. Informe a **nova senha** desejada e confirme-a no campo seguinte.
3. A senha deve ter entre **6 e 72 caracteres**.
4. Clique em **Salvar nova senha**.

> Após salvar, a nova senha entra em vigor imediatamente no próximo acesso.
        """)

    with st.expander("📌 Primeiro acesso"):
        st.markdown("""
- Ao receber um usuário novo, o sistema exige a troca de senha antes de liberar o acesso às demais telas.
- Escolha uma senha segura que apenas você conhece.
- Em caso de dúvidas ou problemas de acesso, entre em contato com o administrador do sistema.
        """)

    with st.expander("⚠️ Segurança"):
        st.markdown("""
- Não compartilhe sua senha com outras pessoas.
- Sua senha é utilizada para confirmar ações sensíveis no sistema, como **liberar uma compra** para refazer.
- Caso suspeite que sua senha foi comprometida, troque-a imediatamente em **Alterar Senha**.
        """)

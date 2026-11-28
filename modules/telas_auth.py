"""Telas de autenticação: login e cadastro de usuário."""
from __future__ import annotations

import time

import streamlit as st

from modules import auth
from modules.telas_ia import limpar_estado_ia

TENTATIVAS_MAX = 5
BLOQUEIO_SEG = 30


def iniciais(nome: str) -> str:
    partes = [p for p in (nome or "").split() if p]
    if not partes:
        return "?"
    if len(partes) == 1:
        return partes[0][:2].upper()
    return (partes[0][0] + partes[-1][0]).upper()


def iniciar_sessao(usuario: dict) -> None:
    """Limpa o estado do simulado e entra com o usuário autenticado."""
    st.session_state["usuario"] = usuario
    st.session_state["sessao"] = None
    st.session_state["resultado"] = None
    st.session_state["questao_t0"] = None
    st.session_state["prova_t0"] = None
    st.session_state.pop("login_falhas", None)
    st.session_state.pop("login_bloqueado_ate", None)
    limpar_estado_ia()


def encerrar_sessao() -> None:
    st.session_state["usuario"] = None
    st.session_state["sessao"] = None
    st.session_state["resultado"] = None
    st.session_state["questao_t0"] = None
    st.session_state["prova_t0"] = None
    limpar_estado_ia()


def _espera_bloqueio() -> float:
    ate = float(st.session_state.get("login_bloqueado_ate") or 0)
    return max(0.0, ate - time.time())


def _contar_falha() -> None:
    falhas = int(st.session_state.get("login_falhas", 0)) + 1
    if falhas >= TENTATIVAS_MAX:
        st.session_state["login_bloqueado_ate"] = time.time() + BLOQUEIO_SEG
        st.session_state["login_falhas"] = 0
    else:
        st.session_state["login_falhas"] = falhas


def _espera_recuperacao() -> float:
    ate = float(st.session_state.get("recuperar_bloqueado_ate") or 0)
    return max(0.0, ate - time.time())


def _contar_falha_recuperacao() -> None:
    """Sem limite, uma resposta curta seria adivinhada por tentativa e erro."""
    falhas = int(st.session_state.get("recuperar_falhas", 0)) + 1
    if falhas >= TENTATIVAS_MAX:
        st.session_state["recuperar_bloqueado_ate"] = time.time() + BLOQUEIO_SEG
        st.session_state["recuperar_falhas"] = 0
    else:
        st.session_state["recuperar_falhas"] = falhas


def _tela_login() -> None:
    if st.session_state.get("recuperar_senha"):
        _tela_recuperar()
        return

    espera = _espera_bloqueio()
    if espera > 0:
        st.warning(
            f"Muitas tentativas. Aguarde {int(espera) + 1}s e clique em Entrar novamente."
        )

    with st.form("form_login", border=False):
        login = st.text_input(
            "Usuário, telefone ou nome completo",
            placeholder="ana.souza",
            autocomplete="username",
        )
        senha = st.text_input("Senha", type="password", autocomplete="current-password")
        entrar = st.form_submit_button("Entrar", type="primary", width="stretch")

    if st.button("Esqueci minha senha", type="tertiary", width="stretch"):
        st.session_state["recuperar_senha"] = True
        st.session_state.pop("recuperar_login", None)
        st.rerun()

    if not entrar:
        return
    if _espera_bloqueio() > 0:
        st.error("Acesso temporariamente bloqueado por excesso de tentativas.")
        return
    if not login.strip() or not senha:
        st.error("Preencha usuário e senha.")
        return

    usuario = auth.autenticar(login, senha)
    if usuario is None:
        _contar_falha()
        st.error("Usuário ou senha inválidos.")
        return
    iniciar_sessao(usuario)
    st.rerun()


def _tela_recuperar() -> None:
    """Redefinição por pergunta de segurança (offline, sem envio de e-mail)."""
    st.caption(
        "A recuperação é só pela pergunta de segurança: este app não envia e-mail. "
        "Se a conta não tiver pergunta cadastrada, não dá para redefinir a senha sozinho."
    )

    if st.button("⟵ Voltar para o login", type="tertiary"):
        st.session_state["recuperar_senha"] = False
        st.session_state.pop("recuperar_login", None)
        st.rerun()

    with st.form("form_recuperar", border=False):
        login = st.text_input(
            "Usuário, telefone ou nome completo",
            value=st.session_state.get("recuperar_login", ""),
            placeholder="ana.souza",
            autocomplete="username",
        )
        consultar = st.form_submit_button("Buscar pergunta de segurança", width="stretch")

    if consultar:
        if not login.strip():
            st.error("Informe o usuário.")
            return
        st.session_state["recuperar_login"] = login.strip()
        st.rerun()

    alvo = st.session_state.get("recuperar_login")
    if not alvo:
        return

    pergunta = auth.pergunta_do_login(alvo)
    if pergunta is None:
        st.error(
            "Não foi possível recuperar esta conta: usuário não encontrado "
            "ou sem pergunta de segurança cadastrada."
        )
        return

    espera = _espera_recuperacao()
    if espera > 0:
        st.warning(
            f"Muitas respostas erradas. Aguarde {int(espera) + 1}s para tentar de novo."
        )

    with st.form("form_resposta", border=False):
        st.markdown(f"**{pergunta}**")
        resposta = st.text_input("Sua resposta", autocomplete="off")
        nova = st.text_input(
            "Nova senha",
            type="password",
            autocomplete="new-password",
            help=f"Mínimo de {auth.SENHA_MIN} caracteres.",
        )
        nova2 = st.text_input("Confirmar nova senha", type="password", autocomplete="new-password")
        redefinir = st.form_submit_button("Redefinir senha", type="primary", width="stretch")

    if not redefinir:
        return
    if _espera_recuperacao() > 0:
        st.error("Recuperação temporariamente bloqueada por excesso de tentativas.")
        return
    try:
        if nova != nova2:
            raise ValueError("As senhas não conferem.")
        usuario = auth.redefinir_com_resposta(alvo, resposta, nova)
    except ValueError as e:
        if "Resposta de segurança incorreta" in str(e):
            _contar_falha_recuperacao()
        st.error(str(e))
        return

    st.session_state["recuperar_senha"] = False
    st.session_state.pop("recuperar_login", None)
    st.session_state.pop("recuperar_falhas", None)
    st.session_state.pop("recuperar_bloqueado_ate", None)
    st.session_state.pop("login_falhas", None)
    st.session_state.pop("login_bloqueado_ate", None)
    iniciar_sessao(usuario)
    st.toast("Senha redefinida. Você já está conectado.", icon="🔑")
    st.rerun()


def _tela_cadastro() -> None:
    with st.form("form_cadastro", border=False):
        nome = st.text_input(
            "Nome completo", placeholder="Maria Silva Andrade", autocomplete="name"
        )
        telefone = st.text_input(
            "Telefone (com DDD)", placeholder="(51) 99812-4477", autocomplete="tel"
        )
        st.caption(f"A senha precisa ter pelo menos {auth.SENHA_MIN} caracteres.")
        senha = st.text_input(
            "Senha",
            type="password",
            autocomplete="new-password",
        )
        senha2 = st.text_input("Confirmar senha", type="password", autocomplete="new-password")
        st.caption(
            "A pergunta de segurança é a única forma de recuperar a senha, "
            "porque o app não envia e-mail. Escolha uma resposta estável."
        )
        pergunta = st.selectbox(
            "Pergunta de segurança",
            auth.PERGUNTAS_SEGURANCA,
            help="Escolha algo que só você saiba e que não mude com o tempo.",
        )
        resposta = st.text_input(
            "Resposta",
            autocomplete="off",
            help="Usada para recuperar a senha. Não diferencia maiúsculas, acentos nem espaços extras.",
        )
        criar = st.form_submit_button("Criar conta", type="primary", width="stretch")

    if not criar:
        return
    try:
        if senha != senha2:
            raise ValueError("As senhas não conferem.")
        usuario = auth.criar_usuario(
            nome, telefone, senha, pergunta=pergunta, resposta=resposta
        )
    except ValueError as e:
        st.error(str(e))
        return

    iniciar_sessao(usuario)
    st.toast(
        f"Conta criada. Seu usuário é {usuario['usuario']} — guarde para entrar de novo.",
        icon="✅",
    )
    st.rerun()


def _lista_demo() -> None:
    if not auth.contar_usuarios():
        return
    demos = {usuario.casefold() for usuario, _, _ in auth.USUARIOS_INICIAIS}
    linhas = [
        {"Usuário": u["usuario"], "Nome": u["nome_completo"]}
        for u in auth.listar_usuarios()
        if u["usuario"].casefold() in demos
    ]
    if not linhas:
        return
    with st.expander("Usuários de demonstração"):
        st.dataframe(linhas, width="stretch", hide_index=True)
        st.caption(
            f"Senha de todos: `{auth.SENHA_PADRAO_DEMO}` · "
            f"resposta de segurança: `{auth.RESPOSTA_PADRAO_DEMO}` "
            "— troque antes de expor o app fora da sua máquina."
        )


def render_auth() -> None:
    st.markdown(
        """
        <div class="hero">
          <span class="badge">Simulador TRT4</span>
          <h1>Simulador de Provas TRT4</h1>
          <p>Entre para continuar seus simulados, ou crie sua conta em segundos.
          Seu histórico, tempo por questão e plano de estudo ficam salvos no seu perfil.</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="auth-wrap">', unsafe_allow_html=True)
    with st.container(border=True, key="auth_card"):
        aba_login, aba_cadastro = st.tabs(["Entrar", "Criar conta"])
        with aba_login:
            _tela_login()
        with aba_cadastro:
            _tela_cadastro()
    _lista_demo()
    st.markdown("</div>", unsafe_allow_html=True)

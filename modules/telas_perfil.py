"""Tela de perfil: dados da conta, troca de senha, pergunta de segurança e cargo-alvo."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import streamlit as st

from modules import auth
from modules.simulador import listar_cargos
from modules.telas_auth import iniciais


def _formatar_data(iso: str | None, com_hora: bool = False) -> str:
    """Converte o timestamp ISO (UTC) para o horário local legível."""
    if not iso:
        return "—"
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        return iso
    try:
        zona = ZoneInfo("America/Sao_Paulo")
    except Exception:
        zona = timezone(timedelta(hours=-3))
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    dt = dt.astimezone(zona)
    return dt.strftime("%d/%m/%Y %H:%M") if com_hora else dt.strftime("%d/%m/%Y")


def _cabecalho(perfil: dict) -> None:
    st.markdown(
        f"""
        <div class="user-chip user-chip-lg">
          <span class="user-avatar">{iniciais(perfil["nome_completo"])}</span>
          <span class="user-info">
            <strong>{perfil["nome_completo"]}</strong>
            <small>@{perfil["usuario"]} · {auth.formatar_telefone(perfil["telefone"])}</small>
          </span>
        </div>
        """,
        unsafe_allow_html=True,
    )


def _aba_dados(perfil: dict) -> None:
    st.write(f"**Nome completo:** {perfil['nome_completo']}")
    st.write(f"**Usuário:** `{perfil['usuario']}`")
    st.write(f"**Telefone:** {auth.formatar_telefone(perfil['telefone'])}")
    st.write(f"**Conta criada em:** {_formatar_data(perfil.get('criado_em'))}")
    st.write(f"**Último acesso:** {_formatar_data(perfil.get('ultimo_acesso'), com_hora=True)}")
    st.caption(
        "Nome, usuário e telefone são fixos nesta versão. "
        "Fale com o responsável pelo app se precisar alterá-los."
    )


def _flash(chave: str, mensagem: str, icone: str = "✅") -> None:
    """Mensagem que sobrevive ao st.rerun() e é exibida uma única vez."""
    st.session_state.setdefault("_flash", {})[chave] = (mensagem, icone)


def _mostrar_flash(chave: str) -> None:
    fila = st.session_state.get("_flash") or {}
    if chave in fila:
        mensagem, icone = fila.pop(chave)
        st.toast(mensagem, icon=icone)
        st.success(mensagem)


def _aba_senha(perfil: dict) -> None:
    with st.form("form_trocar_senha", border=False):
        atual = st.text_input("Senha atual", type="password", autocomplete="current-password")
        nova = st.text_input(
            "Nova senha",
            type="password",
            autocomplete="new-password",
            help=f"Mínimo de {auth.SENHA_MIN} caracteres.",
        )
        nova2 = st.text_input("Confirmar nova senha", type="password", autocomplete="new-password")
        trocar = st.form_submit_button("Trocar senha", type="primary", width="stretch")

    if not trocar:
        return
    try:
        if nova != nova2:
            raise ValueError("As senhas não conferem.")
        auth.alterar_senha(perfil["id"], atual, nova)
    except ValueError as e:
        st.error(str(e))
        return
    st.success("Senha alterada.")
    st.toast("Senha alterada com sucesso.", icon="🔒")


def _aba_seguranca(perfil: dict) -> None:
    _mostrar_flash("pergunta_seguranca")

    if perfil.get("tem_pergunta"):
        st.info(
            "Você já tem uma pergunta de segurança. Definir outra substitui a anterior."
        )
    else:
        st.warning(
            "Sem pergunta de segurança você não consegue recuperar a senha sozinho. "
            "Cadastre uma agora."
        )

    with st.form("form_pergunta", border=False):
        pergunta = st.selectbox(
            "Pergunta de segurança",
            auth.PERGUNTAS_SEGURANCA,
            help="Escolha algo que só você saiba e que não mude com o tempo.",
        )
        resposta = st.text_input(
            "Resposta",
            autocomplete="off",
            help="Não diferencia maiúsculas, acentos nem espaços extras.",
        )
        senha_atual = st.text_input(
            "Senha atual", type="password", autocomplete="current-password"
        )
        salvar = st.form_submit_button("Salvar pergunta", type="primary", width="stretch")

    if not salvar:
        return
    try:
        auth.definir_pergunta_seguranca(perfil["id"], senha_atual, pergunta, resposta)
    except ValueError as e:
        st.error(str(e))
        return
    _flash("pergunta_seguranca", "Pergunta de segurança salva.", "🔐")
    st.rerun()


def _aba_cargo_alvo(perfil: dict) -> None:
    _mostrar_flash("cargo_alvo")

    st.caption(
        "Selecione seu cargo-alvo para filtrar simulados para questões desse cargo. "
        "Deixe vazio para usar todas as questões."
    )

    cargos = listar_cargos()
    opcoes = [""] + cargos
    atual = perfil.get("cargo_alvo") or ""
    try:
        idx = opcoes.index(atual)
    except ValueError:
        idx = 0

    with st.form("form_cargo_alvo", border=False):
        cargo = st.selectbox(
            "Cargo-alvo",
            opcoes,
            index=idx,
            format_func=lambda c: c if c else "— (todos os cargos)",
            help="Simulados priorizarão questões deste cargo. Se houver poucas, usa todas.",
        )
        salvar = st.form_submit_button("Salvar cargo-alvo", type="primary", width="stretch")

    if not salvar:
        return
    try:
        # Passa o usuário atual como ator (atualiza o próprio cargo-alvo)
        perfil_atualizado = auth.atualizar_cargo_alvo(perfil["id"], cargo if cargo else None, ator=perfil)
    except (ValueError, PermissionError) as e:
        st.error(str(e))
        return
    # Atualiza a sessão com o cargo_alvo atualizado
    st.session_state["usuario"]["cargo_alvo"] = perfil_atualizado.get("cargo_alvo")
    _flash("cargo_alvo", "Cargo-alvo atualizado.", "🎯")
    st.rerun()


def render_perfil(usuario: dict) -> None:
    perfil = auth.perfil_completo(usuario["id"])
    if not perfil:
        st.error("Não foi possível carregar seu perfil.")
        return

    st.subheader("Meu perfil")
    _cabecalho(perfil)

    aba_dados, aba_senha, aba_seguranca, aba_cargo = st.tabs(
        ["Dados da conta", "Trocar senha", "Pergunta de segurança", "Cargo-alvo"]
    )
    with aba_dados:
        _aba_dados(perfil)
    with aba_senha:
        _aba_senha(perfil)
    with aba_seguranca:
        _aba_seguranca(perfil)
    with aba_cargo:
        _aba_cargo_alvo(perfil)

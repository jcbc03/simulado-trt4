"""Página Administração — só o papel master."""
from __future__ import annotations

from pathlib import Path
from typing import Any

import streamlit as st

from modules import auth
from modules.db import count_questoes, descricao_banco, migrar_sqlite_para_postgres, usando_postgres
from modules.historico import importar_upload, limpar_historico
from modules.importar_questoes import importar_padrao
from modules.telas_ia import render_status_ia


def render_admin(usuario: dict[str, Any]) -> None:
    try:
        auth.exigir_master(usuario)
    except PermissionError as e:
        st.error(str(e))
        return

    st.markdown("### Administração")
    st.caption("Acesso total do master: usuários, banco, histórico e diagnóstico.")

    aba_users, aba_banco, aba_diag = st.tabs(
        ["Usuários", "Banco e questões", "Diagnóstico"]
    )

    with aba_users:
        _usuarios(usuario)
    with aba_banco:
        _banco(usuario)
    with aba_diag:
        _diagnostico()


def _usuarios(ator: dict[str, Any]) -> None:
    st.subheader("Criar usuário")
    with st.form("admin_criar_usuario"):
        nome = st.text_input("Nome completo")
        login = st.text_input("Usuário (login)", help="Deixe em branco para gerar a partir do nome.")
        telefone = st.text_input("Telefone (DDD + número)")
        senha = st.text_input("Senha inicial", type="password")
        papel = st.selectbox("Papel", [auth.PAPEL_ALUNO, auth.PAPEL_MASTER])
        criar = st.form_submit_button("Criar", type="primary")
    if criar:
        try:
            novo = auth.criar_usuario(
                nome,
                telefone,
                senha,
                papel=papel,
                usuario_login=login or None,
                ator=ator,
            )
            st.success(f"Usuário {novo['usuario']} criado ({novo['papel']}).")
            st.rerun()
        except (ValueError, PermissionError) as e:
            st.error(str(e))

    st.subheader("Contas")
    try:
        linhas = auth.listar_usuarios(ator=ator)
    except PermissionError as e:
        st.error(str(e))
        return
    if not linhas:
        st.info("Nenhum usuário cadastrado.")
        return

    rotulos = {
        int(u["id"]): f"{u['nome_completo']} (@{u['usuario']}) · {u['papel']}"
        + ("" if u.get("ativo", 1) else " · inativo")
        for u in linhas
    }
    escolhido = st.selectbox(
        "Selecionar usuário",
        list(rotulos),
        format_func=lambda i: rotulos[i],
    )
    alvo = next(u for u in linhas if int(u["id"]) == int(escolhido))

    c1, c2 = st.columns(2)
    with c1:
        st.write(f"**Telefone:** {auth.formatar_telefone(alvo['telefone'])}")
        st.write(f"**Papel:** {alvo['papel']}")
        st.write(f"**Ativo:** {'sim' if alvo.get('ativo', 1) else 'não'}")
    with c2:
        st.write(f"**Criado:** {alvo.get('criado_em') or '—'}")
        st.write(f"**Último acesso:** {alvo.get('ultimo_acesso') or '—'}")

    with st.form("admin_editar_usuario"):
        nome_e = st.text_input("Nome completo", value=alvo["nome_completo"])
        tel_e = st.text_input("Telefone", value=alvo["telefone"])
        papel_e = st.selectbox(
            "Papel",
            [auth.PAPEL_ALUNO, auth.PAPEL_MASTER],
            index=0 if alvo["papel"] != auth.PAPEL_MASTER else 1,
        )
        ativo_e = st.checkbox("Conta ativa", value=bool(alvo.get("ativo", 1)))
        salvar = st.form_submit_button("Salvar alterações")
    if salvar:
        try:
            auth.atualizar_usuario(
                int(alvo["id"]),
                nome_completo=nome_e,
                telefone=tel_e,
                papel=papel_e,
                ativo=ativo_e,
                ator=ator,
            )
            st.success("Usuário atualizado.")
            st.rerun()
        except (ValueError, PermissionError) as e:
            st.error(str(e))

    with st.form("admin_reset_senha"):
        nova = st.text_input("Nova senha", type="password")
        nova2 = st.text_input("Confirmar nova senha", type="password")
        reset = st.form_submit_button("Resetar senha")
    if reset:
        try:
            if nova != nova2:
                raise ValueError("As senhas não conferem.")
            auth.redefinir_senha_admin(int(alvo["id"]), nova, ator=ator)
            st.success("Senha redefinida.")
        except (ValueError, PermissionError) as e:
            st.error(str(e))

    st.divider()
    if st.checkbox("Confirmar limpeza do histórico deste usuário", key="admin_limpar_hist"):
        if st.button("Limpar histórico do usuário selecionado"):
            try:
                auth.exigir_master(ator)
                n = limpar_historico(usuario_id=int(alvo["id"]))
                st.warning(f"Histórico limpo ({n} registros).")
            except PermissionError as e:
                st.error(str(e))


def _banco(ator: dict[str, Any]) -> None:
    st.subheader("Questões")
    st.metric("Questões no banco", count_questoes())
    up = st.file_uploader(
        "Importar JSON ou Excel (não apaga usuários nem histórico)",
        type=["json", "xlsx"],
    )
    if up and st.button("Importar arquivo"):
        try:
            auth.exigir_master(ator)
            n = importar_upload(up)
            st.success(f"Banco agora com {n} questões.")
            st.rerun()
        except Exception as e:
            st.error(str(e))

    st.divider()
    st.subheader("Reimportar banco padrão")
    st.warning(
        "Substitui as questões a partir do JSON do repositório. "
        "Por padrão não apaga usuários. Se marcar a opção abaixo, "
        "o histórico também será limpo (ação irreversível)."
    )
    limpar_hist = st.checkbox(
        "Também apagar todo o histórico ao reimportar",
        value=False,
        key="admin_reimport_hist",
    )
    if st.button("Reimportar questões padrão"):
        try:
            auth.exigir_master(ator)
            n = importar_padrao(
                regenerar_json=True,
                limpar_questoes=True,
                limpar_historico=limpar_hist,
            )
            st.success(f"Reimportadas {n} questões.")
            st.rerun()
        except Exception as e:
            st.error(str(e))


def _diagnostico() -> None:
    st.subheader("Banco de dados")
    info = descricao_banco()
    st.write(f"**Tipo:** {info['tipo']}")
    if info.get("url"):
        st.write(f"**URL:** `{info['url']}`")
    if info.get("caminho"):
        st.write(f"**Caminho:** `{info['caminho']}`")
    st.write(
        "**Persistente:** sim (Postgres)"
        if info.get("persistente")
        else "**Persistente:** não — SQLite no Streamlit Cloud zera a cada redeploy"
    )
    if not usando_postgres():
        st.info(
            "Defina `DATABASE_URL` nos secrets para gravar usuários e histórico "
            "fora do disco efêmero do Community Cloud."
        )

    st.divider()
    st.subheader("Migração SQLite → PostgreSQL")
    if not usando_postgres():
        st.warning("Migração só disponível quando usando PostgreSQL (DATABASE_URL configurado).")
    else:
        st.caption(
            "Migra usuários e histórico do banco SQLite local (data/trt4.db) para o PostgreSQL. "
            "Não apaga dados já existentes no PostgreSQL."
        )
        if st.button("Executar migração", type="primary"):
            try:
                with st.spinner("Migrando dados..."):
                    resultado = migrar_sqlite_para_postgres()
                st.success(
                    f"Migração concluída: {resultado['usuarios']} usuários e "
                    f"{resultado['historico']} registros de histórico migrados."
                )
                st.rerun()
            except Exception as e:
                st.error(f"Erro na migração: {e}")

    st.subheader("Inteligência artificial")
    render_status_ia()

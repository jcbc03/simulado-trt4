"""Blocos de interface da IA: status, correção, insights e plano."""
from __future__ import annotations

import hashlib
from typing import Any

import streamlit as st

from modules.ia_gemini import (
    enriquecer_plano,
    feedback_questao,
    insights_desempenho,
    status_ia,
)


def limpar_estado_ia() -> None:
    """Remove caches de UI da IA (logout / novo simulado)."""
    for chave in ("ia_fb", "ia_insights", "ia_plano", "ia_fb_indice"):
        st.session_state.pop(chave, None)


def render_status_ia() -> None:
    info = status_ia()
    st.caption(info.get("mensagem") or "IA em modo local.")


def render_feedback_resultado(detalhe: list[dict[str, Any]] | None) -> None:
    itens = list(detalhe or [])
    if not itens:
        return
    st.subheader("Correção da questão")
    opcoes = list(range(len(itens)))
    padrao = next((i for i, item in enumerate(itens) if not item.get("correta")), 0)
    # Streamlit guarda o índice na session_state; prova nova menor pode estourar.
    atual = st.session_state.get("ia_fb_indice")
    if not isinstance(atual, int) or atual not in opcoes:
        st.session_state["ia_fb_indice"] = padrao
    indice = st.selectbox(
        "Questão do simulado",
        opcoes,
        format_func=lambda i: _rotulo_questao(i, itens[i]),
        key="ia_fb_indice",
    )
    item = itens[int(indice)]
    token = f"{item.get('id')}:{item.get('resposta')}:{item.get('gabarito')}"
    info = status_ia()
    previa = feedback_questao(item, usar_api=False)
    guardado = st.session_state.get("ia_fb")
    if guardado and guardado.get("token") == token:
        previa = guardado["out"]
    if info.get("disponivel") and previa.get("fonte") != "gemini":
        if st.button("Gerar correção com Gemini", key="ia_fb_btn"):
            with st.spinner("Preparando a correção..."):
                previa = feedback_questao(item, usar_api=True)
                st.session_state["ia_fb"] = {"token": token, "out": previa}
            _sincronizar_sidebar(info, previa)
    _mostrar(previa)


def render_insights(resumo: dict[str, Any], por_disciplina, criticos) -> None:
    st.subheader("Leitura do desempenho")
    disc = _registros(por_disciplina, 12)
    crit = _registros(criticos, 8)
    info = status_ia()
    token = _token_payload({"resumo": resumo, "disc": disc[:5], "crit": crit[:5]})
    previa = insights_desempenho(resumo, disc, crit, usar_api=False)
    guardado = st.session_state.get("ia_insights")
    if guardado and guardado.get("token") == token:
        previa = guardado["out"]
    if info.get("disponivel") and previa.get("fonte") != "gemini":
        if st.button("Gerar leitura com Gemini", key="ia_btn_insights"):
            with st.spinner("Lendo seu desempenho..."):
                previa = insights_desempenho(resumo, disc, crit, usar_api=True)
                st.session_state["ia_insights"] = {"token": token, "out": previa}
            _sincronizar_sidebar(info, previa)
    _mostrar(previa)


def render_enriquecer_plano(plano: dict[str, Any]) -> None:
    st.subheader("Ajuste do plano")
    info = status_ia()
    focos = [
        f"{p.get('disciplina')}|{p.get('topico')}|{p.get('trilha')}"
        for p in list(plano.get("prioridades") or [])[:6]
        if isinstance(p, dict)
    ]
    token = _token_payload(
        {
            "nivel": plano.get("nivel_geral"),
            "focos": focos,
            "dias": len(plano.get("calendario") or []),
            "orientacao": plano.get("orientacao"),
        }
    )
    previa = enriquecer_plano(plano, usar_api=False)
    guardado = st.session_state.get("ia_plano")
    if guardado and guardado.get("token") == token:
        previa = guardado["out"]
    if info.get("disponivel") and previa.get("fonte") != "gemini":
        if st.button("Enriquecer plano com Gemini", key="ia_btn_plano"):
            with st.spinner("Ajustando o plano..."):
                previa = enriquecer_plano(plano, usar_api=True)
                st.session_state["ia_plano"] = {"token": token, "out": previa}
            _sincronizar_sidebar(info, previa)
    _mostrar(previa)


def _token_payload(payload: Any) -> str:
    bruto = repr(payload)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:24]


def _rotulo_questao(indice: int, item: dict[str, Any]) -> str:
    if item.get("correta"):
        marca = "acertou"
    elif item.get("resposta"):
        marca = "errou"
    else:
        marca = "em branco"
    disciplina = item.get("disciplina") or "Questão"
    topico = item.get("topico") or ""
    return f"{indice + 1}. {disciplina} · {topico} · {marca}"


def _registros(tabela, limite: int) -> list[dict[str, Any]]:
    if tabela is None:
        return []
    try:
        if getattr(tabela, "empty", False):
            return []
        to_dict = getattr(tabela, "to_dict", None)
        if callable(to_dict):
            linhas = to_dict(orient="records")
        elif isinstance(tabela, list):
            linhas = tabela
        else:
            return []
    except Exception:
        return []
    return list(linhas)[:limite]


def _sincronizar_sidebar(info: dict[str, Any], previa: dict[str, Any]) -> None:
    """Atualiza a barra lateral quando o modelo que respondeu não é o configurado."""
    modelo = previa.get("modelo")
    if modelo and modelo != info.get("modelo"):
        st.rerun()


def _mostrar(out: dict[str, Any] | None) -> None:
    dados = out or {}
    st.markdown(dados.get("texto") or "Sem comentário disponível.")
    if dados.get("fonte") == "gemini":
        extra = " Resposta reaproveitada do cache." if dados.get("cache") else ""
        modelo = dados.get("modelo")
        if modelo:
            st.caption(f"Gerado pelo Gemini · {modelo}.{extra}")
        else:
            st.caption(f"Gerado pelo Gemini.{extra}")
    elif dados.get("erro"):
        st.warning(
            "O Gemini não respondeu agora; mostrei o texto local. "
            f"Detalhe: {dados['erro']}"
        )
    else:
        st.caption("Modo local, sem consulta ao Gemini.")

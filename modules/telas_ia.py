"""Blocos de interface da IA: status, correção, insights e plano."""
from __future__ import annotations

from typing import Any

import streamlit as st

from modules.ia_gemini import (
    enriquecer_plano,
    feedback_questao,
    insights_desempenho,
    status_ia,
)


def render_status_ia() -> None:
    info = status_ia()
    st.caption(info.get("mensagem") or "IA em modo local.")


def render_feedback_resultado(detalhe: list[dict[str, Any]] | None) -> None:
    itens = list(detalhe or [])
    if not itens:
        return
    st.subheader("Correção da questão")
    padrao = next((i for i, item in enumerate(itens) if not item.get("correta")), 0)
    indice = st.selectbox(
        "Questão do simulado",
        list(range(len(itens))),
        index=padrao,
        format_func=lambda i: _rotulo_questao(i, itens[i]),
        key="ia_fb_indice",
    )
    item = itens[int(indice)]
    token = f"{item.get('id')}:{item.get('resposta')}"
    if st.button("Gerar correção desta questão", key="ia_fb_btn"):
        with st.spinner("Preparando a correção..."):
            st.session_state["ia_fb"] = {"token": token, "out": feedback_questao(item)}
    guardado = st.session_state.get("ia_fb")
    if guardado and guardado.get("token") == token:
        _mostrar(guardado["out"])
    else:
        st.caption(
            "Mostra o gabarito e o tema. Com o Gemini ativo, a explicação fica mais detalhada."
        )


def render_insights(resumo: dict[str, Any], por_disciplina, criticos) -> None:
    st.subheader("Leitura do desempenho")
    disc = _registros(por_disciplina, 12)
    crit = _registros(criticos, 8)
    info = status_ia()
    previa = insights_desempenho(resumo, disc, crit, usar_api=False)
    if info.get("disponivel") and previa.get("fonte") != "gemini":
        if st.button("Gerar leitura com Gemini", key="ia_btn_insights"):
            with st.spinner("Lendo seu desempenho..."):
                previa = insights_desempenho(resumo, disc, crit, usar_api=True)
    _mostrar(previa)


def render_enriquecer_plano(plano: dict[str, Any]) -> None:
    st.subheader("Ajuste do plano")
    info = status_ia()
    previa = enriquecer_plano(plano, usar_api=False)
    if info.get("disponivel") and previa.get("fonte") != "gemini":
        if st.button("Enriquecer plano com Gemini", key="ia_btn_plano"):
            with st.spinner("Ajustando o plano..."):
                previa = enriquecer_plano(plano, usar_api=True)
    _mostrar(previa)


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


def _mostrar(out: dict[str, Any] | None) -> None:
    dados = out or {}
    st.markdown(dados.get("texto") or "Sem comentário disponível.")
    if dados.get("fonte") == "gemini":
        extra = " Resposta reaproveitada do cache." if dados.get("cache") else ""
        st.caption(f"Gerado pelo Gemini.{extra}")
    else:
        st.caption("Modo local, sem consulta ao Gemini.")

"""Blocos de interface da IA: status, correção, insights e plano."""
from __future__ import annotations

import hashlib
import json
from typing import Any

import streamlit as st

from modules.ia_gemini import (
    enriquecer_plano,
    feedback_questao,
    insights_desempenho,
    limpar_pausas_ia,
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
    token = _token_feedback(item)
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
    _mostrar(previa, chave_sessao="ia_fb")


def render_insights(resumo: dict[str, Any], por_disciplina, criticos) -> None:
    st.subheader("Leitura do desempenho")
    disc = _registros(por_disciplina, 12)
    crit = _registros(criticos, 8)
    info = status_ia()
    token = _token_insights(resumo, disc, crit)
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
    _mostrar(previa, chave_sessao="ia_insights")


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
    _mostrar(previa, chave_sessao="ia_plano")


def _token_payload(payload: Any) -> str:
    bruto = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(bruto.encode("utf-8")).hexdigest()[:24]


def _nativo(valor: Any) -> Any:
    if hasattr(valor, "item"):
        try:
            return valor.item()
        except Exception:
            return str(valor)
    return valor


def _texto(valor: Any) -> str:
    valor = _nativo(valor)
    if valor is None:
        return ""
    return str(valor).strip()


def _inteiro(valor: Any) -> int:
    valor = _nativo(valor)
    try:
        if valor is None or valor == "":
            return 0
        return int(valor)
    except (TypeError, ValueError):
        return 0


def _decimal(valor: Any) -> float:
    valor = _nativo(valor)
    try:
        if valor is None or valor == "":
            return 0.0
        numero = float(valor)
    except (TypeError, ValueError):
        return 0.0
    if numero != numero:
        return 0.0
    return round(numero, 1)


def _token_insights(
    resumo: dict[str, Any] | None,
    disc: list[dict[str, Any]],
    crit: list[dict[str, Any]],
) -> str:
    """Identidade estável da análise. Ignora colunas cruas que mudam entre reruns."""
    base = resumo or {}
    return _token_payload(
        {
            "resumo": {
                "respostas": _inteiro(base.get("respostas")),
                "sessoes": _inteiro(base.get("sessoes")),
                "pct_acerto": _decimal(base.get("pct_acerto")),
                "tempo_medio": _decimal(base.get("tempo_medio")),
            },
            "disc": [
                {
                    "disciplina": _texto(linha.get("disciplina")),
                    "acertos": _inteiro(linha.get("acertos")),
                    "total": _inteiro(linha.get("total")),
                    "pct_acerto": _decimal(linha.get("pct_acerto")),
                    "tempo_medio": _decimal(linha.get("tempo_medio")),
                }
                for linha in disc[:5]
                if isinstance(linha, dict)
            ],
            "crit": [
                {
                    "disciplina": _texto(linha.get("disciplina")),
                    "topico": _texto(linha.get("topico")),
                    "pct_acerto": _decimal(linha.get("pct_acerto")),
                    "tempo_medio": _decimal(linha.get("tempo_medio")),
                    "score_critico": _decimal(linha.get("score_critico")),
                }
                for linha in crit[:5]
                if isinstance(linha, dict)
            ],
        }
    )


def _token_feedback(item: dict[str, Any]) -> str:
    qid = item.get("id")
    if qid is None:
        qid = item.get("id_questao")
    qid = _nativo(qid)
    try:
        qid_txt = str(int(qid)) if qid is not None and qid != "" else ""
    except (TypeError, ValueError):
        qid_txt = _texto(qid)
    return f"{qid_txt}:{_texto(item.get('resposta')).upper()[:1]}:{_texto(item.get('gabarito')).upper()[:1]}"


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


def _mostrar(out: dict[str, Any] | None, *, chave_sessao: str | None = None) -> None:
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
        st.info(dados["erro"])
        if dados.get("pode_tentar") and st.button(
            "Tentar de novo",
            key=f"ia_retry_{chave_sessao or 'geral'}",
        ):
            limpar_pausas_ia()
            if chave_sessao:
                st.session_state.pop(chave_sessao, None)
            st.rerun()

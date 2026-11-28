"""Lê configuração do ambiente e, no Streamlit Cloud, de st.secrets."""

from __future__ import annotations

import os

_VERDADEIROS = {"1", "true", "yes", "on", "sim"}


def valor(*nomes: str) -> str:
    """Primeiro valor não vazio em os.environ; se faltar, tenta st.secrets no nível raiz.

    No Community Cloud as chaves de raiz já viram variável de ambiente, mas
    st.secrets cobre o caso em que isso ainda não aconteceu (ou o valor veio
    só pelo painel de Secrets).
    """
    for nome in nomes:
        bruto = os.getenv(nome)
        if bruto is not None and str(bruto).strip():
            return str(bruto).strip()
    try:
        import streamlit as st

        secrets = st.secrets
    except Exception:
        return ""
    for nome in nomes:
        try:
            if nome not in secrets:
                continue
            texto = str(secrets[nome] or "").strip()
        except Exception:
            continue
        if texto:
            return texto
    return ""


def ligado(nome: str, *, padrao: bool) -> bool:
    bruto = valor(nome)
    if not bruto:
        return padrao
    return bruto.lower() in _VERDADEIROS

"""Rótulos e formatos mostrados ao aluno."""
from __future__ import annotations

from datetime import datetime

import pandas as pd

from modules.historico import format_tempo

ROTULOS = {
    "id": "Questão",
    "disciplina": "Disciplina",
    "topico": "Tópico",
    "subtopico": "Subtópico",
    "pct_acerto": "% de acerto",
    "tempo_medio": "Tempo médio",
    "tempo_esperado": "Tempo esperado",
    "score_critico": "Pontuação crítica",
    "questoes_sugeridas": "Questões do dia",
    "revisao_espacada": "Revisão espaçada",
    "enunciado": "Enunciado",
    "prova_ref": "Referência",
    "acertos": "Acertos",
    "total": "Questões",
    "trilha": "Trilha",
    "motivo": "Motivo",
    "data": "Data",
    "foco_disciplina": "Disciplina",
    "foco_topico": "Tópico",
    "atividade": "Atividade",
    "ano": "Ano",
    "banca": "Banca",
    "dificuldade": "Dificuldade",
    "peso": "Peso",
    "cargo": "Cargo",
    "nivel_geral": "Nível",
}

_TEMPO = {"tempo_medio", "tempo_esperado"}
_PCT = {"pct_acerto"}
_DATA = {"data"}


def fmt_num(valor, casas: int = 1) -> str:
    try:
        texto = f"{float(valor):.{casas}f}"
    except (TypeError, ValueError):
        return "—"
    return texto.replace(".", ",")


def fmt_pct(valor) -> str:
    return f"{fmt_num(valor)}%"


def fmt_data(valor) -> str:
    if valor is None or (isinstance(valor, float) and valor != valor):
        return "—"
    texto = str(valor).strip()
    if not texto or texto.lower() == "none":
        return "—"
    try:
        return datetime.fromisoformat(texto[:10]).strftime("%d/%m/%Y")
    except ValueError:
        return texto


def banca_visivel(valor) -> str:
    texto = "" if valor is None else str(valor).strip()
    if not texto or texto.lower() == "none":
        return "—"
    # Banco didático: não exibir "FCC" nem marcas de estilo; apenas fontes reais terão banca
    if texto.lower() == "fcc":
        return "—"
    return texto


def n_em_branco(n: int) -> str:
    n = int(n)
    if n == 1:
        return "1 questão em branco"
    return f"{n} questões em branco"


def preparar_tabela(df: pd.DataFrame) -> pd.DataFrame:
    if df is None or df.empty:
        return df
    out = df.copy()
    for coluna in out.columns:
        if coluna in _PCT:
            out[coluna] = out[coluna].map(lambda v: fmt_pct(v) if pd.notna(v) else "—")
        elif coluna in _TEMPO:
            out[coluna] = out[coluna].map(lambda v: format_tempo(v) if pd.notna(v) else "—")
        elif coluna in _DATA:
            out[coluna] = out[coluna].map(fmt_data)
        elif coluna in {"banca", "prova_ref"}:
            out[coluna] = out[coluna].map(banca_visivel)
        elif coluna == "revisao_espacada":
            out[coluna] = out[coluna].map(lambda v: "—" if v is None or str(v).strip().lower() in {"", "none"} else v)
        else:
            out[coluna] = out[coluna].map(
                lambda v: "—" if v is None or (isinstance(v, str) and v.strip().lower() == "none") else v
            )
    return out.rename(columns={c: ROTULOS.get(c, c) for c in out.columns})

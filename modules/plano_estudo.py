from __future__ import annotations

from datetime import date, timedelta
from typing import Any

import pandas as pd

from modules.analise import por_topico, resumo_geral, top_criticos
from modules.db import connect


TRILHAS = {
    "básico": "Fundamentos e legislação literal; 40–60 min/dia; foco em definição e princípios.",
    "intermediário": "Casos no estilo da banca; 60–90 min/dia; misturar teoria e 15–20 questões.",
    "avançado": "Simulados cronometrados e revisão espaçada; 90–120 min/dia.",
}
_ATIVIDADES = (
    "Leia o ponto central e resolva um bloco curto.",
    "Refaça só o que errou, sem abrir matéria nova.",
    "Faça um simulado cronometrado deste tópico.",
    "Explique o gabarito em voz alta e anote a regra.",
    "Misture este tópico com outro da mesma disciplina.",
    "Revise o resumo do dia e feche com 10 questões.",
    "Descanse a teoria e só treine tempo de prova.",
)


def _nivel(pct: float) -> str:
    if pct >= 75:
        return "avançado"
    if pct >= 50:
        return "intermediário"
    return "básico"


def gerar_plano(df: pd.DataFrame, dias: int = 14, questoes_por_dia: int = 20) -> dict[str, Any]:
    resumo = resumo_geral(df)
    criticos = top_criticos(df, 10)
    nivel = _nivel(float(resumo["pct_acerto"]))

    if criticos.empty:
        foco = [
            {"disciplina": "Língua Portuguesa", "topico": "Interpretação de texto", "motivo": "alta frequência em provas"},
            {"disciplina": "Matemática e Raciocínio Lógico", "topico": "Lógica proposicional", "motivo": "peso em gerais"},
            {"disciplina": "Direito do Trabalho", "topico": "Jornada", "motivo": "específico de alto peso"},
        ]
        trilhas = [{"topico": f["topico"], "disciplina": f["disciplina"], "trilha": "básico", "motivo": f["motivo"]} for f in foco]
    else:
        trilhas = []
        for _, row in criticos.iterrows():
            trilha = "básico" if row["pct_acerto"] < 50 else ("intermediário" if row["pct_acerto"] < 75 else "avançado")
            tempo = float(row["tempo_medio"] or 0)
            total = int(row["total"] or 0)
            if total <= 0 or tempo <= 0:
                motivo = "ainda sem tentativas neste tópico"
            elif float(row["score_critico"] or 0) >= 40 and float(row["pct_acerto"] or 0) < 50:
                motivo = "baixo acerto e tempo alto"
            else:
                motivo = "desempenho irregular"
            trilhas.append(
                {
                    "disciplina": row["disciplina"],
                    "topico": row["topico"],
                    "trilha": trilha,
                    "pct_acerto": float(row["pct_acerto"]),
                    "tempo_medio": tempo,
                    "score_critico": float(row["score_critico"]),
                    "motivo": motivo,
                }
            )

    calendario = []
    inicio = date.today()
    foco_ciclo = trilhas[:6] or [{"disciplina": "Geral", "topico": "Revisão ampla", "trilha": nivel}]
    for i in range(dias):
        dia = inicio + timedelta(days=i)
        item = foco_ciclo[i % len(foco_ciclo)]
        # revisão espaçada: dias 3,7,14 revisitam o 1º crítico
        revisao = None
        if i in (2, 6, 13) and trilhas:
            revisao = trilhas[0]
        calendario.append(
            {
                "data": dia.isoformat(),
                "questoes_sugeridas": questoes_por_dia,
                "foco_disciplina": item["disciplina"],
                "foco_topico": item["topico"],
                "trilha": item.get("trilha", nivel),
                "atividade": _ATIVIDADES[i % len(_ATIVIDADES)],
                "revisao_espacada": (
                    f"{revisao['disciplina']} / {revisao['topico']}" if revisao else None
                ),
            }
        )

    return {
        "nivel_geral": nivel,
        "resumo": resumo,
        "prioridades": trilhas[:10],
        "calendario": calendario,
        "questoes_por_dia": questoes_por_dia,
        "orientacao": (
            "Priorize tópicos com baixo acerto e alto tempo. "
            "No simulado completo, gerais peso 1 e específicas peso 2."
        ),
    }


def sugerir_questoes(disciplina: str | None = None, topico: str | None = None, n: int = 20, db_path=None, cargo: str | None = None) -> list[dict]:
    """Completa até n questões: primeiro o tópico, depois a disciplina, depois o banco."""

    def _buscar(where: str, params: list, limite: int, excluir: set[int]) -> list:
        if limite <= 0:
            return []
        filtro_cargo = "AND cargo = ?" if cargo else ""
        sql = f"""
            SELECT id, enunciado, disciplina, topico, dificuldade, ano, peso
            FROM questoes
            WHERE ativo = 1 {filtro_cargo} AND ({where})
            ORDER BY RANDOM()
            LIMIT ?
        """
        with connect(db_path) as conn:
            extra = [cargo] if cargo else []
            rows = conn.execute(sql, tuple(extra + params + [limite + len(excluir)])).fetchall()
        saida = []
        for row in rows:
            if int(row["id"]) in excluir:
                continue
            saida.append(dict(row))
            if len(saida) >= limite:
                break
        return saida

    achados: list[dict] = []
    vistos: set[int] = set()

    def _juntar(rows: list) -> None:
        for row in rows:
            if len(achados) >= n:
                return
            achados.append(row)
            vistos.add(int(row["id"]))

    if disciplina and topico:
        _juntar(_buscar("disciplina = ? AND topico = ?", [disciplina, topico], n, vistos))
    if disciplina and len(achados) < n:
        _juntar(_buscar("disciplina = ?", [disciplina], n - len(achados), vistos))
    if len(achados) < n:
        _juntar(_buscar("1=1", [], n - len(achados), vistos))
    return achados[:n]


def plano_para_dataframe(plano: dict[str, Any]) -> tuple[pd.DataFrame, pd.DataFrame]:
    pri = pd.DataFrame(plano["prioridades"])
    cal = pd.DataFrame(plano["calendario"])
    return pri, cal

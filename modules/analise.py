from __future__ import annotations

from typing import Any

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from modules.db import read_sql


def carregar_historico(db_path=None, usuario_id: int | None = None, cargo: str | None = None) -> pd.DataFrame:
    filtros = [
        "h.resposta_usuario IS NOT NULL",
        "trim(h.resposta_usuario) != ''",
        "q.ativo = 1",
    ]
    params_list: list = []
    if usuario_id is not None:
        filtros.append("h.usuario_id = ?")
        params_list.append(int(usuario_id))
    if cargo:
        filtros.append("q.cargo = ?")
        params_list.append(cargo)
    filtro = "WHERE " + " AND ".join(filtros)
    params = tuple(params_list)
    sql = f"""
        SELECT h.id, h.id_questao, h.resposta_usuario, h.correta, h.tempo_segundos,
               h.data_hora, h.sessao_id, h.modo, h.usuario_id,
               q.disciplina, q.topico, q.subtopico, q.peso, q.ano, q.dificuldade,
               q.tempo_medio_esperado
        FROM historico h
        JOIN questoes q ON q.id = h.id_questao
        {filtro}
        ORDER BY h.data_hora DESC
        """
    return read_sql(sql, params, db_path)


def resumo_geral(df: pd.DataFrame) -> dict[str, Any]:
    if df.empty:
        return {
            "respostas": 0,
            "pct_acerto": 0.0,
            "tempo_medio": 0.0,
            "sessoes": 0,
        }
    return {
        "respostas": int(len(df)),
        "pct_acerto": round(100 * float(df["correta"].mean()), 1),
        "tempo_medio": round(float(df["tempo_segundos"].mean()), 1),
        "sessoes": int(df["sessao_id"].nunique()),
    }


def por_disciplina(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["disciplina", "acertos", "total", "pct_acerto", "tempo_medio"])
    g = (
        df.groupby("disciplina", as_index=False)
        .agg(
            acertos=("correta", "sum"),
            total=("correta", "count"),
            tempo_medio=("tempo_segundos", "mean"),
        )
    )
    g["pct_acerto"] = (100 * g["acertos"] / g["total"]).round(1)
    g["tempo_medio"] = g["tempo_medio"].round(1)
    return g.sort_values("pct_acerto")


def por_topico(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(
            columns=["disciplina", "topico", "acertos", "total", "pct_acerto", "tempo_medio", "score_critico"]
        )
    g = (
        df.groupby(["disciplina", "topico"], as_index=False)
        .agg(
            acertos=("correta", "sum"),
            total=("correta", "count"),
            tempo_medio=("tempo_segundos", "mean"),
            tempo_esperado=("tempo_medio_esperado", "mean"),
        )
    )
    g["pct_acerto"] = (100 * g["acertos"] / g["total"]).round(1)
    g["tempo_medio"] = g["tempo_medio"].round(1)
    # gargalo: acerto ruim (0-100) + lentidão relativa (0-100), pesos 65/35
    tempo_rel = (g["tempo_medio"] / g["tempo_esperado"].clip(lower=1)).clip(upper=3)
    tempo_score = (tempo_rel / 3 * 100).clip(0, 100)
    g["score_critico"] = ((100 - g["pct_acerto"]) * 0.65 + tempo_score * 0.35).round(1)
    return g.sort_values("score_critico", ascending=False)


def top_criticos(df: pd.DataFrame, n: int = 10) -> pd.DataFrame:
    return por_topico(df).head(n)


def _style_fig(fig, template: str = "plotly_white", colors: dict | None = None):
    c = colors or {}
    font_color = c.get("font", "#152033")
    grid_color = c.get("grid", "rgba(0,0,0,0.1)")

    # Estilo base para todos os gráficos
    fig.update_layout(
        template=template,
        paper_bgcolor=c.get("paper", "rgba(0,0,0,0)"),
        plot_bgcolor=c.get("plot", "rgba(0,0,0,0)"),
        font=dict(color=font_color, family="Instrument Sans, Segoe UI, sans-serif"),
        title=dict(font=dict(color=font_color, size=16)),
        margin=dict(l=40, r=24, t=56, b=40),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, x=0, font=dict(color=font_color)),
    )

    # Estilo dos eixos (cartesianos). Figuras polares (radar) não têm eixos x/y.
    # Obs.: "titlefont" foi removido no Plotly 6+; usar title=dict(font=...).
    eh_polar = any(getattr(t, "type", "") in ("scatterpolar", "barpolar", "scatterpolargl") for t in fig.data)
    if c.get("grid") and not eh_polar:
        eixo = dict(
            gridcolor=grid_color,
            zerolinecolor=grid_color,
            tickfont=dict(color=font_color),
            title=dict(font=dict(color=font_color)),
        )
        fig.update_xaxes(**eixo)
        fig.update_yaxes(**eixo)

    # Estilo para gráficos polares (radar)
    fig.update_layout(
        polar=dict(
            radialaxis=dict(
                gridcolor=grid_color,
                tickfont=dict(color=font_color),
                showticklabels=True,
            ),
            angularaxis=dict(
                gridcolor=grid_color,
                tickfont=dict(color=font_color),
            ),
            bgcolor="rgba(0,0,0,0)",
        )
    )

    return fig


def fig_radar_disciplinas(df: pd.DataFrame, template: str = "plotly_white", colors: dict | None = None):
    g = por_disciplina(df)
    try:
        from modules.simulador import listar_disciplinas

        nomes = listar_disciplinas()
    except Exception:
        nomes = []
    if nomes:
        base = pd.DataFrame({"disciplina": nomes})
        g = base.merge(g, on="disciplina", how="left")
    if g.empty or g["pct_acerto"].notna().sum() == 0:
        fig = go.Figure()
        fig.update_layout(title="Sem dados ainda")
        return _style_fig(fig, template, colors)
    accent = (colors or {}).get("accent", "#c4a35a")
    fig = go.Figure()
    fig.add_trace(
        go.Scatterpolar(
            r=g["pct_acerto"],
            theta=g["disciplina"],
            fill="toself",
            name="% de acerto",
            line=dict(color=accent),
            fillcolor="rgba(196,163,90,0.25)",
            connectgaps=False,
        )
    )
    tempo = g["tempo_medio"]
    tempo_max = float(tempo.max()) if tempo.notna().any() else 0
    fig.add_trace(
        go.Scatterpolar(
            r=(tempo / tempo_max * 100).round(1) if tempo_max else tempo,
            theta=g["disciplina"],
            fill="toself",
            name="tempo (quanto maior, mais lento)",
            line=dict(color="#6e90a8"),
            fillcolor="rgba(110,144,168,0.18)",
            connectgaps=False,
        )
    )
    fig.update_layout(
        polar=dict(
            radialaxis=dict(visible=True, range=[0, 100]),
            angularaxis=dict(
                categoryarray=nomes or None,
                categoryorder="array" if nomes else "trace",
            ),
        ),
        title="Mapa de desempenho por disciplina",
        margin=dict(l=70, r=70, t=70, b=40),
    )
    return _style_fig(fig, template, colors)


def fig_heatmap_topicos(df: pd.DataFrame, template: str = "plotly_white", colors: dict | None = None):
    g = por_topico(df)
    if g.empty:
        fig = go.Figure()
        fig.update_layout(title="Sem dados ainda")
        return _style_fig(fig, template, colors)
    pivot = g.pivot_table(index="disciplina", columns="topico", values="pct_acerto", aggfunc="mean")
    fig = px.imshow(
        pivot,
        color_continuous_scale="RdYlGn",
        aspect="auto",
        labels=dict(x="Tópico", y="Disciplina", color="% de acerto"),
        title="Mapa de acerto por disciplina e tópico",
    )
    fig.update_xaxes(tickangle=35)
    fig.update_layout(height=max(360, 42 * len(pivot.index) + 160))
    return _style_fig(fig, template, colors)


def fig_tempo_vs_acerto(df: pd.DataFrame, template: str = "plotly_white", colors: dict | None = None):
    g = por_topico(df)
    if g.empty:
        fig = go.Figure()
        fig.update_layout(title="Sem dados ainda")
        return _style_fig(fig, template, colors)
    fig = px.scatter(
        g,
        x="tempo_medio",
        y="pct_acerto",
        size="total",
        color="score_critico",
        hover_name="topico",
        hover_data={"disciplina": True, "topico": False, "tempo_medio": ":.0f", "pct_acerto": ":.0f"},
        text="topico",
        color_continuous_scale="YlOrRd",
        title="Onde o tempo alto coincide com pouco acerto",
        labels={
            "tempo_medio": "Tempo médio (segundos)",
            "pct_acerto": "% de acerto",
            "score_critico": "Pontuação crítica",
            "disciplina": "Disciplina",
            "topico": "Tópico",
        },
    )
    return _style_fig(fig, template, colors)

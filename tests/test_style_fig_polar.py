"""_style_fig não pode quebrar com figuras polares (radar) nem cartesianas."""
import plotly.graph_objects as go

from modules.analise import _style_fig

CORES = {"font": "#152033", "grid": "rgba(0,0,0,0.1)", "paper": "#fff", "plot": "#fff"}


def test_style_fig_scatterpolar_sem_erro():
    fig = go.Figure(go.Scatterpolar(r=[1, 2, 3], theta=["a", "b", "c"], fill="toself"))
    _style_fig(fig, colors=CORES)


def test_style_fig_cartesiano_sem_erro():
    fig = go.Figure(go.Bar(x=["a", "b"], y=[1, 2]))
    fig.update_xaxes(title_text="Disciplina")
    _style_fig(fig, colors=CORES)
    assert fig.layout.xaxis.title.text == "Disciplina"

from __future__ import annotations

import sys
import time
from pathlib import Path

import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from modules.analise import (
    carregar_historico,
    fig_heatmap_topicos,
    fig_radar_disciplinas,
    fig_tempo_vs_acerto,
    por_disciplina,
    resumo_geral,
    top_criticos,
)
from modules.apresentacao import banca_visivel, fmt_pct, fmt_num, n_em_branco, preparar_tabela
from modules.auth import eh_master, garantir_master, garantir_usuarios_iniciais
from modules.cargos import obter_cargo_alvo
from modules.edital import cargo_edital
from modules.db import count_questoes, init_db, invalidate_count_questoes_cache, read_sql, usando_postgres
from modules.historico import format_tempo, limpar_historico
from modules.importar_questoes import importar_padrao
from modules.plano_estudo import gerar_plano, plano_para_dataframe, sugerir_questoes
from modules.simulador import (
    anterior,
    criar_sessao,
    finalizar,
    listar_anos,
    listar_disciplinas,
    marcar_revisao,
    navegar,
    proxima,
    questao_atual,
    registrar_tempo,
    responder,
)
from modules.telas_admin import render_admin
from modules.telas_auth import encerrar_sessao, iniciais, render_auth
from modules.telas_ia import (
    limpar_estado_ia,
    render_enriquecer_plano,
    render_feedback_resultado,
    render_insights,
    render_status_ia,
)
from modules.telas_perfil import render_perfil

st.set_page_config(
    page_title="Simulador TRT4",
    page_icon="⚖️",
    layout="wide",
    initial_sidebar_state="auto",
)

W = "stretch"


def bootstrap() -> None:
    init_db()
    garantir_master()
    garantir_usuarios_iniciais()
    # Só popula questões se o banco estiver vazio — nunca apaga usuarios/historico.
    # Usa o banco real e reativa as já existentes (importação idempotente).
    invalidate_count_questoes_cache()  # lê a contagem real, não um valor antigo em cache
    if count_questoes() == 0:
        json_path = ROOT / "data" / "banco_real" / "BANCO_REAL_TRT4.json"
        if not json_path.exists():
            raise FileNotFoundError(
                f"Banco real não encontrado em {json_path}. "
                "Coloque o arquivo BANCO_REAL_TRT4.json em data/banco_real/ e faça novo deploy."
            )
        importar_padrao(
            regenerar_json=False,
            limpar_questoes=False,
            limpar_historico=False,
            arquivar=True,
        )


def load_css() -> None:
    css = (ROOT / "assets" / "styles.css").read_text(encoding="utf-8")
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


THEMES = {
    "Claro": {
        "text": "#152033",
        "text_muted": "#5c6678",
        "surface": "#fffcf7",
        "border": "rgba(21, 32, 51, 0.10)",
        "border_strong": "rgba(21, 32, 51, 0.16)",
        "shadow": "0 8px 24px rgba(21, 32, 51, 0.06)",
        "app_bg": (
            "radial-gradient(900px 420px at 100% -5%, rgba(196,163,90,0.14), transparent 55%),"
            "linear-gradient(180deg, #f3efe7 0%, #ebe6dc 100%)"
        ),
        "sidebar_bg": "linear-gradient(180deg, #faf7f1 0%, #f0ebe2 100%)",
        "header_bg": "rgba(243, 239, 231, 0.78)",
        "hero_bg": (
            "radial-gradient(900px 360px at 8% -20%, rgba(196,163,90,0.35), transparent 55%),"
            "linear-gradient(135deg, #12253a 0%, #1a3550 48%, #234860 100%)"
        ),
        "hero_text": "#f7f3ea",
        "hero_sub": "rgba(247,243,234,0.88)",
        "hero_border": "rgba(18, 37, 58, 0.35)",
        "hero_shadow": "0 22px 48px rgba(18, 37, 58, 0.18)",
        "input_bg": "#fffcf7",
        "secondary_btn_bg": "#fffcf7",
        "surface_2": "#f3efe7",
        "chart_surface": "#fffcf7",
        "progress_track": "#e6dfd2",
        "plotly": "plotly_white",
        "fig": {
            "paper": "#fffcf7",
            "plot": "#f3efe7",
            "font": "#152033",
            "grid": "rgba(21,32,51,0.10)",
            "accent": "#c4a35a",
        },
    },
    "Escuro": {
        "text": "#e8e3d9",
        "text_muted": "#98a1af",
        "surface": "#12171f",
        "border": "rgba(232, 227, 217, 0.08)",
        "border_strong": "rgba(232, 227, 217, 0.14)",
        "shadow": "0 10px 28px rgba(0, 0, 0, 0.32)",
        "app_bg": (
            "radial-gradient(1000px 480px at 0% -10%, rgba(196,163,90,0.08), transparent 45%),"
            "radial-gradient(800px 500px at 100% 110%, rgba(56,110,150,0.08), transparent 50%),"
            "linear-gradient(180deg, #07090c 0%, #0b0f14 55%, #0a1018 100%)"
        ),
        "sidebar_bg": "linear-gradient(180deg, #0a0d12 0%, #0d1219 100%)",
        "header_bg": "rgba(7, 9, 12, 0.78)",
        "hero_bg": (
            "radial-gradient(900px 380px at 12% -30%, rgba(196,163,90,0.20), transparent 50%),"
            "linear-gradient(145deg, #0a1018 0%, #101820 45%, #142030 100%)"
        ),
        "hero_text": "#f3eee4",
        "hero_sub": "rgba(232, 227, 217, 0.78)",
        "hero_border": "rgba(232, 227, 217, 0.08)",
        "hero_shadow": "0 24px 56px rgba(0, 0, 0, 0.45)",
        "input_bg": "#161c26",
        "secondary_btn_bg": "#161c26",
        "surface_2": "#181f29",
        "chart_surface": "#12171f",
        "progress_track": "#1a222e",
        "plotly": "plotly_dark",
        "fig": {
            "paper": "#12171f",
            "plot": "#0b0f14",
            "font": "#e8e3d9",
            "grid": "rgba(232,227,217,0.10)",
            "accent": "#c4a35a",
        },
    },
}


def apply_theme(tema: str) -> None:
    t = THEMES[tema]
    st.session_state["plotly_template"] = t["plotly"]
    st.session_state["theme_colors"] = t["fig"]
    root = "".join(f"--{k.replace('_', '-')}: {v};" for k, v in t.items() if k != "fig")
    st.markdown(f"<style>:root{{{root}}}</style>", unsafe_allow_html=True)


def flush_tempo() -> None:
    sess = st.session_state.get("sessao")
    if not sess or sess.finalizada:
        return
    t0 = st.session_state.get("questao_t0")
    if t0 is None:
        return
    registrar_tempo(sess, time.time() - t0)
    st.session_state["questao_t0"] = time.time()


def start_timer() -> None:
    st.session_state["questao_t0"] = time.time()
    if "prova_t0" not in st.session_state or st.session_state.get("prova_t0") is None:
        st.session_state["prova_t0"] = time.time()


def painel_cronometro() -> None:
    """Relógio no navegador: o Streamlit só redesenha a página ao clicar."""
    sess = st.session_state.get("sessao")
    if not sess or sess.finalizada:
        return
    q = questao_atual(sess)
    t0 = st.session_state.get("questao_t0")
    p0 = st.session_state.get("prova_t0")
    if t0 is None:
        st.session_state["questao_t0"] = t0 = time.time()
    if p0 is None:
        st.session_state["prova_t0"] = p0 = time.time()
    tempo_q = int((q.tempo_segundos if q else 0) + (time.time() - t0))
    tempo_p = int(time.time() - p0)
    esperado = format_tempo(q.tempo_medio_esperado if q else 90)
    components.html(
        f"""
        <div id="relogio" style="display:flex;gap:1.2rem;font:600 1.05rem/1.3 'Segoe UI',sans-serif;color:#152033"></div>
        <script>
        const t0 = Date.now();
        const baseQ = {tempo_q};
        const baseP = {tempo_p};
        function fmt(s) {{
          s = Math.max(0, Math.floor(s));
          const m = Math.floor(s / 60), sec = s % 60;
          return String(m).padStart(2, "0") + ":" + String(sec).padStart(2, "0");
        }}
        function tick() {{
          const d = (Date.now() - t0) / 1000;
          document.getElementById("relogio").textContent =
            "Questão " + fmt(baseQ + d) + "   ·   Prova " + fmt(baseP + d) +
            "   ·   Esperado {esperado}";
        }}
        tick();
        setInterval(tick, 1000);
        </script>
        """,
        height=36,
    )


def _tabela_resultado(detalhe: list) -> pd.DataFrame:
    linhas = []
    for item in detalhe or []:
        resposta = item.get("resposta")
        em_branco = not (isinstance(resposta, str) and resposta.strip())
        if item.get("correta") and not em_branco:
            acertou = "Sim"
        elif em_branco:
            acertou = "Em branco"
        else:
            acertou = "Não"
        linhas.append(
            {
                "Questão": item.get("id"),
                "Disciplina": item.get("disciplina"),
                "Tópico": item.get("topico"),
                "Resposta": "—" if em_branco else str(resposta).strip(),
                "Gabarito": item.get("gabarito") or "—",
                "Acertou": acertou,
                "Tempo": format_tempo(float(item.get("tempo") or 0)),
                "Peso": item.get("peso"),
            }
        )
    return pd.DataFrame(linhas)


def persistir_estado(sess, escolha, marcar) -> None:
    """Grava resposta/tempo só quando há seleção explícita; mantém em branco caso contrário."""
    if isinstance(escolha, str) and escolha:
        responder(sess, escolha)
    marcar_revisao(sess, marcar)


# Bootstrap só roda uma vez por sessão (evita init_db/garantir_master repetidos)
if "_bootstrapped" not in st.session_state:
    bootstrap()
    st.session_state["_bootstrapped"] = True

load_css()

if "tema" not in st.session_state:
    st.session_state["tema"] = "Claro"
if "sessao" not in st.session_state:
    st.session_state["sessao"] = None
if "resultado" not in st.session_state:
    st.session_state["resultado"] = None
if "usuario" not in st.session_state:
    st.session_state["usuario"] = None

# Tela de login sempre no tema claro: o Streamlit renderiza os widgets com o
# tema do config.toml (claro), então um :root escuro criaria contraste quebrado.
if st.session_state["usuario"] is None:
    apply_theme("Claro")
    render_auth()
    st.stop()

usuario = st.session_state["usuario"]
usuario_id = int(usuario["id"])
cargo_alvo = obter_cargo_alvo(usuario_id)

with st.sidebar:
    st.markdown("### Simulador TRT4")
    st.caption(
        "online · dados salvos na nuvem"
        if usando_postgres()
        else "modo local · dados neste computador"
    )
    st.markdown(
        f"""
        <div class="user-chip">
          <span class="user-avatar">{iniciais(usuario["nome_completo"])}</span>
          <span class="user-info">
            <strong>{usuario["nome_completo"]}</strong>
            <small>@{usuario["usuario"]}</small>
          </span>
        </div>
        """,
        unsafe_allow_html=True,
    )
    if st.button("Sair da conta", width="stretch"):
        encerrar_sessao()
        st.rerun()
    st.divider()
    st.caption(f"Cargo-alvo: {cargo_alvo}")
    tema = st.radio(
        "Aparência",
        ["Claro", "Escuro"],
        horizontal=True,
        index=0 if st.session_state.get("tema", "Claro") == "Claro" else 1,
        help="Tema claro (papel) ou escuro (tinta profunda).",
        key="tema_radio",
    )
    # Atualiza o tema apenas se mudou, para evitar reruns desnecessários
    if st.session_state.get("tema") != tema:
        st.session_state["tema"] = tema
        st.rerun()
    admin = eh_master(usuario)
    paginas = [
        "Dashboard",
        "Simulado",
        "Análise",
        "Plano de estudo",
        "Banco de questões",
        "Meu perfil",
    ]
    if admin:
        paginas.append("Administração")
    pagina_url = st.query_params.get("pagina", "Dashboard")
    if isinstance(pagina_url, list):
        pagina_url = pagina_url[0] if pagina_url else "Dashboard"
    if pagina_url not in paginas:
        pagina_url = "Dashboard"
    if st.session_state.get("_pagina_url") != pagina_url:
        st.session_state["nav"] = pagina_url
        st.session_state["_pagina_url"] = pagina_url
    pagina = st.radio("Navegação", paginas, key="nav")
    if pagina != st.query_params.get("pagina"):
        st.query_params["pagina"] = pagina
        st.session_state["_pagina_url"] = pagina
    if st.session_state.get("_fechou_sidebar") != pagina:
        st.session_state["_fechou_sidebar"] = pagina
        components.html(
            """
            <script>
            const w = window.parent;
            if (w.innerWidth < 900) {
              const btn = w.document.querySelector('[data-testid="stSidebarCollapseButton"]');
              if (btn) btn.click();
            }
            </script>
            """,
            height=0,
        )
    st.divider()
    render_status_ia()
    st.metric("Questões no banco", count_questoes())
    if st.checkbox("Quero limpar meu histórico", key="confirmar_limpar"):
        if st.button("Limpar meu histórico"):
            n = limpar_historico(usuario_id=usuario_id)
            st.session_state["confirmar_limpar"] = False
            st.warning(f"Histórico limpo ({n} registros)")
            st.rerun()

# Aplica o tema uma única vez após a sidebar
apply_theme(st.session_state.get("tema", "Claro"))
template = st.session_state.get("plotly_template", "plotly_white")
tc = st.session_state.get("theme_colors")

if pagina == "Meu perfil":
    render_perfil(usuario)
    st.stop()

if pagina == "Administração":
    if not eh_master(usuario):
        st.error("Ação restrita ao administrador.")
        st.stop()
    render_admin(usuario)
    st.stop()

st.markdown(
    """
    <div class="hero">
      <span class="badge">TRT4</span>
      <h1>Simulador de Provas TRT4</h1>
      <p>Questões reais do TRT4 (FCC): 30 gerais (peso 1) + 30 específicas (peso 2),
      cronômetro por questão, mapa de gargalos e plano de nivelamento personalizado.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

hist = carregar_historico(usuario_id=usuario_id, cargo=cargo_alvo)
resumo = resumo_geral(hist)
andamento = st.session_state.get("sessao")
if pagina != "Simulado" and andamento is not None and not andamento.finalizada:
    st.warning("Você saiu no meio de um simulado. Ele continua salvo nesta sessão.")
    if st.button("Retomar simulado"):
        st.session_state["nav"] = "Simulado"
        st.session_state["_pagina_url"] = "Simulado"
        st.query_params["pagina"] = "Simulado"
        st.rerun()

if pagina == "Dashboard":
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Respostas", resumo["respostas"])
    c2.metric("% de acerto", fmt_pct(resumo["pct_acerto"]))
    c3.metric("Tempo médio", format_tempo(resumo["tempo_medio"]))
    c4.metric("Sessões", resumo["sessoes"])

    left, right = st.columns(2)
    with left:
        st.plotly_chart(fig_radar_disciplinas(hist, template, tc), width=W, key="dash_radar")
        st.caption("O radar mostra o percentual de acerto. Disciplina sem tentativa fica sem área pintada.")
    with right:
        st.plotly_chart(fig_tempo_vs_acerto(hist, template, tc), width=W, key="dash_scatter")
        st.caption("Cada ponto é um tópico. À direita, mais tempo; abaixo, menos acerto.")

    st.subheader("Top 10 tópicos críticos")
    crit = top_criticos(hist, 10)
    if crit.empty:
        st.info("Faça um simulado para gerar o mapa de pontos fortes e fracos.")
    else:
        st.dataframe(preparar_tabela(crit), width=W, hide_index=True, height=320)

elif pagina == "Simulado":
    with st.expander(
        "Configurar novo simulado",
        expanded=st.session_state["sessao"] is None and not st.session_state.get("resultado"),
    ):
        modos = ["completo", "disciplina", "prova_antiga", "erros", "revisao"]
        # Cargo do edital (Téc. Adm): o simulado pelo edital vira o padrão.
        if cargo_alvo == cargo_edital():
            modos.insert(0, "edital")
        else:
            modos.insert(1, "edital")
        modo = st.selectbox(
            "Modo",
            modos,
            format_func=lambda m: {
                "edital": "Simulado pelo edital TRT4 2026 (Téc. Adm · 30 gerais + 30 específicas)",
                "completo": "Simulado completo (60q · peso 1+2)",
                "disciplina": "Por disciplina",
                "prova_antiga": "Prova antiga (por ano)",
                "erros": "Só erros",
                "revisao": "Modo revisão rápida",
            }[m],
        )
        disc = None
        ano = None
        if modo == "disciplina":
            disc = st.selectbox("Disciplina", listar_disciplinas())
        if modo == "prova_antiga":
            anos = listar_anos()
            ano = st.selectbox("Ano de referência", anos) if anos else None
        quantidade = st.number_input(
            "Quantidade de questões",
            min_value=1,
            max_value=60,
            value=15 if modo == "revisao" else 60 if modo in ("completo", "edital") else 20,
            step=1,
        )
        if modo == "edital":
            st.caption(
                "Questões reais FCC/TRT4 distribuídas conforme o Edital nº 01/2026 "
                "(30 gerais peso 1 + 30 específicas peso 2). O edital não fixa o nº por "
                "disciplina; a divisão é igual dentro de cada bloco. Questões fora do edital "
                "ou desatualizadas ficam de fora."
            )
        if st.button("Iniciar", type="primary"):
            try:
                invalidate_count_questoes_cache()
                if count_questoes() == 0:
                    raise ValueError(
                        "O banco de questões está vazio. Peça ao administrador para "
                        "reimportar o banco real (Admin → Questões → Reimportar banco real)."
                    )
                # Mesmo cargo-alvo mostrado na barra lateral e no Perfil.
                nova = criar_sessao(
                    modo,
                    disciplina=disc,
                    ano=ano,
                    quantidade=int(quantidade),
                    usuario_id=usuario_id,
                    cargo=cargo_alvo,
                )
                if not nova.questoes:
                    raise ValueError(
                        "Nenhuma questão encontrada para esse filtro. "
                        "Escolha outro modo, disciplina ou ano."
                    )
                st.session_state["sessao"] = nova
                limpar_estado_ia()
                st.session_state["resultado"] = None
                st.session_state["prova_t0"] = time.time()
                start_timer()
                st.rerun()
            except ValueError as e:
                st.warning(str(e))
            except Exception as e:
                st.error(str(e))

    sess = st.session_state.get("sessao")
    if sess and not sess.finalizada and questao_atual(sess) is not None:
        q = questao_atual(sess)
        total = len(sess.questoes)
        chave_resp = f"resp_{sess.sessao_id}_{sess.indice}"
        marcada_agora = st.session_state.get(chave_resp)
        respondidas = 0
        for i, qq in enumerate(sess.questoes):
            if i == sess.indice and isinstance(marcada_agora, str) and marcada_agora.strip():
                respondidas += 1
            elif qq.resposta:
                respondidas += 1
        st.progress((sess.indice + 1) / total, text=f"Questão {sess.indice + 1} de {total} · {respondidas} respondidas")
        painel_cronometro()

        info_ed = (sess.metadados or {}).get("edital")
        if info_ed and sess.indice == 0:
            for aviso in info_ed.get("avisos", []):
                st.info(aviso)
        if info_ed and q.cargo and q.cargo != cargo_edital():
            st.caption(f"Questão de outro cargo ({q.cargo}), usada para completar a disciplina do edital.")

        st.caption(
            f"{q.prova_ref or ''} · {q.disciplina} · {q.topico} · peso {q.peso} · "
            f"{banca_visivel(q.banca)}"
        )

        st.markdown(f'<div class="questao-box">{q.enunciado}</div>', unsafe_allow_html=True)
        labels = list(q.alternativas.keys())
        idx = labels.index(q.resposta) if q.resposta in labels else None
        st.markdown(
            '<div class="alternativas-html">'
            + "".join(f"<p><b>{k})</b> {q.alternativas[k]}</p>" for k in labels)
            + "</div>",
            unsafe_allow_html=True,
        )
        escolha = st.radio(
            "Sua resposta",
            options=labels,
            horizontal=True,
            format_func=lambda k: k,
            index=idx,
            key=f"resp_{sess.sessao_id}_{sess.indice}",
        )
        marcar = st.checkbox(
            "Marcar para revisão",
            value=q.marcada_revisao,
            key=f"rev_{sess.sessao_id}_{sess.indice}",
        )

        st.caption("Navegação rápida (● respondida · ◆ revisão · ○ em branco)")
        por_linha = 6
        for inicio in range(0, total, por_linha):
            nav_cols = st.columns(por_linha)
            for offset in range(por_linha):
                i = inicio + offset
                if i >= total:
                    break
                qq = sess.questoes[i]
                if qq.marcada_revisao:
                    label = f"◆{i+1}"
                elif qq.resposta:
                    label = f"●{i+1}"
                else:
                    label = f"○{i+1}"
                if nav_cols[offset].button(label, key=f"nav_{sess.sessao_id}_{i}"):
                    flush_tempo()
                    persistir_estado(sess, escolha, marcar)
                    navegar(sess, i)
                    start_timer()
                    st.rerun()

        b1, b2 = st.columns(2)
        if b1.button("⟵ Anterior"):
            flush_tempo()
            persistir_estado(sess, escolha, marcar)
            anterior(sess)
            start_timer()
            st.rerun()
        if b2.button("Próxima ⟶"):
            flush_tempo()
            persistir_estado(sess, escolha, marcar)
            proxima(sess)
            start_timer()
            st.rerun()
        c_ir, c_num, c_fim = st.columns([1, 1, 2])
        destino = c_num.number_input("Ir para", min_value=1, max_value=total, value=sess.indice + 1)
        if c_ir.button("Ir"):
            flush_tempo()
            persistir_estado(sess, escolha, marcar)
            navegar(sess, int(destino) - 1)
            start_timer()
            st.rerun()
        if c_fim.button("Finalizar e ver gabarito", type="primary"):
            flush_tempo()
            persistir_estado(sess, escolha, marcar)
            brancos = sum(1 for qq in sess.questoes if not qq.resposta)
            if brancos and not st.session_state.get("confirmar_fim"):
                st.session_state["confirmar_fim"] = True
                st.rerun()
            st.session_state["confirmar_fim"] = False
            st.session_state["resultado"] = finalizar(sess)
            st.session_state["prova_t0"] = None
            st.rerun()
        if st.session_state.get("confirmar_fim"):
            brancos = sum(1 for qq in sess.questoes if not qq.resposta)
            st.warning(f"{n_em_branco(brancos)}. Elas contam como erro se você finalizar agora.")
            if st.button("Finalizar mesmo assim", type="primary"):
                flush_tempo()
                persistir_estado(sess, escolha, marcar)
                st.session_state["confirmar_fim"] = False
                st.session_state["resultado"] = finalizar(sess)
                st.session_state["prova_t0"] = None
                st.rerun()

    resultado = st.session_state.get("resultado")
    if resultado:
        st.success(
            f"Acertos: {resultado['acertos']}/{resultado['total']} "
            f"({fmt_pct(resultado['pct_acerto'])}) · Pontos: {fmt_num(resultado['pontos'])}/{fmt_num(resultado['pontos_max'])} "
            f"({fmt_pct(resultado['pct_pontos'])}) · Tempo: {format_tempo(resultado['tempo_total'])}"
        )
        if resultado.get("respondidas", 0) < resultado["total"]:
            faltam = resultado["total"] - resultado["respondidas"]
            st.warning(f"{n_em_branco(faltam)} — contam como erro no resultado.")
        det = _tabela_resultado(resultado["detalhe"])
        st.dataframe(det, width=W, hide_index=True, height=320)
        render_feedback_resultado(resultado.get("detalhe") or [])
        if not det.empty:
            st.plotly_chart(
                fig_radar_disciplinas(carregar_historico(usuario_id=usuario_id, cargo=cargo_alvo), template, tc),
                width=W,
                key="resultado_radar",
            )
        if st.button("Novo simulado"):
            limpar_estado_ia()
            st.session_state["sessao"] = None
            st.session_state["resultado"] = None
            st.session_state["prova_t0"] = None
            st.session_state["questao_t0"] = None
            st.rerun()

elif pagina == "Análise":
    if hist.empty:
        st.info("Sem histórico. Conclua um simulado primeiro.")
    else:
        render_insights(resumo, por_disciplina(hist), top_criticos(hist, 10))
        st.plotly_chart(fig_heatmap_topicos(hist, template, tc), width=W, key="analise_heat")
        st.caption("Verde é mais acerto. Célula vazia significa que o tópico não foi tentado nessa disciplina.")
        st.plotly_chart(fig_radar_disciplinas(hist, template, tc), width=W, key="analise_radar")
        st.plotly_chart(fig_tempo_vs_acerto(hist, template, tc), width=W, key="analise_scatter")
        st.subheader("Desempenho por disciplina")
        st.dataframe(preparar_tabela(por_disciplina(hist)), width=W, hide_index=True, height=320)
        st.subheader("Tópicos mais críticos")
        st.dataframe(preparar_tabela(top_criticos(hist, 10)), width=W, hide_index=True, height=320)

elif pagina == "Plano de estudo":
    plano = gerar_plano(hist, dias=14, questoes_por_dia=20)
    st.write(f"**Nível geral:** {plano['nivel_geral']}")
    st.write(plano["orientacao"])
    render_enriquecer_plano(plano)
    pri, cal = plano_para_dataframe(plano)
    st.subheader("Prioridades")
    st.dataframe(preparar_tabela(pri), width=W, hide_index=True, height=320)
    st.subheader("Calendário de 14 dias")
    st.dataframe(preparar_tabela(cal), width=W, hide_index=True, height=320)
    if not pri.empty and "disciplina" in pri.columns:
        foco = pri.iloc[0]
        st.subheader("Sugestão de questões para hoje")
        sug = sugerir_questoes(
            foco.get("disciplina"),
            foco.get("topico"),
            n=int(plano.get("questoes_por_dia") or 20),
            cargo=cargo_alvo,
        )
        st.dataframe(preparar_tabela(pd.DataFrame(sug)), width=W, hide_index=True, height=320)

elif pagina == "Banco de questões":
    st.caption(
        "Consulta ao banco de questões reais. Importação e reimportação ficam na página "
        "Administração (só o master)."
    )
    df = read_sql(
        """
        SELECT id, ano, banca, disciplina, topico, dificuldade, peso, prova_ref, cargo,
               substr(enunciado, 1, 140) AS enunciado
        FROM questoes
        WHERE ativo = 1
        ORDER BY ano DESC, disciplina, id
        """
    )
    f1, f2, f3 = st.columns(3)
    anos = ["Todos"] + sorted([int(a) for a in df["ano"].dropna().unique()], reverse=True) if not df.empty else ["Todos"]
    ano_f = f1.selectbox("Ano", anos)
    discs = ["Todas"] + sorted(df["disciplina"].unique().tolist()) if not df.empty else ["Todas"]
    disc_f = f2.selectbox("Disciplina", discs)
    pesos = ["Todos", 1, 2]
    peso_f = f3.selectbox("Peso", pesos)
    view = df.copy()
    if not view.empty:
        if ano_f != "Todos":
            view = view[view["ano"] == ano_f]
        if disc_f != "Todas":
            view = view[view["disciplina"] == disc_f]
        if peso_f != "Todos":
            view = view[view["peso"] == peso_f]
    st.caption(
        "Questões reais de provas anteriores do TRT4 (FCC), com gabarito definitivo."
    )
    st.dataframe(preparar_tabela(view), width=W, hide_index=True, height=320)
    if not view.empty:
        rotulos = {
            int(row.id): f"{int(row.id)} · {row.disciplina} · {row.topico}"
            for row in view.itertuples(index=False)
        }
        escolhida = st.selectbox("Ver questão", list(rotulos), format_func=lambda i: rotulos[i])
        from modules.db import connect

        with connect() as conn:
            questao = conn.execute(
                """
                SELECT enunciado, alt_a, alt_b, alt_c, alt_d, alt_e, gabarito
                FROM questoes WHERE id = ?
                """,
                (int(escolhida),),
            ).fetchone()
        if questao:
            st.markdown(f'<div class="questao-box">{questao["enunciado"]}</div>', unsafe_allow_html=True)
            for letra, campo in (("A", "alt_a"), ("B", "alt_b"), ("C", "alt_c"), ("D", "alt_d"), ("E", "alt_e")):
                st.markdown(f"**{letra})** {questao[campo]}", unsafe_allow_html=True)
            if st.toggle("Mostrar gabarito", value=False):
                st.success(f"Gabarito: {questao['gabarito']}")

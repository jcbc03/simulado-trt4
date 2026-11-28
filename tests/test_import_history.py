"""Testes de importação sem perda de histórico."""
import json
from pathlib import Path

import pytest


def test_importar_json_preserva_historico_e_usuarios(init_test_db: Path):
    """importar_json com limpar_historico=False preserva historico e usuarios."""
    from modules.importar_questoes import importar_json
    from modules.db import connect
    from modules.historico import limpar_historico
    from modules.auth import contar_usuarios

    # Verificar estado inicial
    with connect(init_test_db) as conn:
        users_before = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
        hist_before = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]

    assert users_before >= 3  # master + 2 alunos
    assert hist_before == 3

    # Criar JSON de importação com questões novas
    json_path = Path("test_import.json")
    questoes_novas = [
        {
            "enunciado": "Nova questão 1",
            "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
            "gabarito": "A",
            "disciplina": "Matemática",
            "topico": "Lógica",
            "subtopico": "Lógica",
            "dificuldade": 2,
            "ano": 2023,
            "banca": "",
            "tempo_medio_esperado": 90,
            "peso": 1,
            "prova_ref": "",
            "cargo": "Técnico Judiciário - Área Administrativa",
        },
        {
            "enunciado": "Nova questão 2",
            "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
            "gabarito": "B",
            "disciplina": "Direito",
            "topico": "Constitucional",
            "subtopico": "Constitucional",
            "dificuldade": 3,
            "ano": 2023,
            "banca": "",
            "tempo_medio_esperado": 90,
            "peso": 2,
            "prova_ref": "",
            "cargo": "Técnico Judiciário - Área Administrativa",
        },
    ]
    json_path.write_text(json.dumps(questoes_novas, ensure_ascii=False), encoding="utf-8")

    try:
        # Importar sem limpar histórico
        n = importar_json(json_path, db_path=init_test_db, limpar_historico=False)

        # Verificar que usuários e histórico foram preservados
        with connect(init_test_db) as conn:
            users_after = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
            hist_after = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]
            questoes_count = conn.execute("SELECT COUNT(*) AS c FROM questoes").fetchone()["c"]

        assert users_after == users_before, "Usuários não devem ser apagados"
        assert hist_after == hist_before, "Histórico não deve ser apagado"
        assert questoes_count >= 4 + 2, "Questões devem ser adicionadas (4 originais + 2 novas)"
    finally:
        json_path.unlink()


def test_importar_json_deduplicacao(init_test_db: Path):
    """Segunda importação do mesmo JSON não duplica questões (dedup)."""
    from modules.importar_questoes import importar_json
    from modules.db import connect

    # Criar JSON com as mesmas questões que já existem no banco
    json_path = Path("test_dedup.json")

    # Buscar uma questão existente no banco
    with connect(init_test_db) as conn:
        row = conn.execute("SELECT * FROM questoes LIMIT 1").fetchone()
        if row:
            questao_existente = dict(row)
            # Usar o mesmo enunciado para testar dedup
            questoes_dedup = [
                {
                    "enunciado": questao_existente["enunciado"],
                    "alt_a": questao_existente["alt_a"],
                    "alt_b": questao_existente["alt_b"],
                    "alt_c": questao_existente["alt_c"],
                    "alt_d": questao_existente["alt_d"],
                    "alt_e": questao_existente["alt_e"],
                    "gabarito": questao_existente["gabarito"],
                    "disciplina": questao_existente["disciplina"],
                    "topico": questao_existente["topico"],
                    "subtopico": questao_existente["subtopico"],
                    "dificuldade": questao_existente["dificuldade"],
                    "ano": questao_existente["ano"],
                    "banca": questao_existente["banca"],
                    "tempo_medio_esperado": questao_existente["tempo_medio_esperado"],
                    "peso": questao_existente["peso"],
                    "prova_ref": questao_existente["prova_ref"],
                    "cargo": questao_existente["cargo"],
                },
                {
                    "enunciado": "Questão completamente nova",
                    "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
                    "gabarito": "A",
                    "disciplina": "Nova",
                    "topico": "Novo",
                    "subtopico": "Novo",
                    "dificuldade": 2,
                    "ano": 2024,
                    "banca": "",
                    "tempo_medio_esperado": 90,
                    "peso": 1,
                    "prova_ref": "",
                    "cargo": "Técnico Judiciário - Área Administrativa",
                },
            ]
            json_path.write_text(json.dumps(questoes_dedup, ensure_ascii=False), encoding="utf-8")

            try:
                # Contar questões antes
                with connect(init_test_db) as conn:
                    count_before = conn.execute("SELECT COUNT(*) AS c FROM questoes").fetchone()["c"]

                # Importar
                n = importar_json(json_path, db_path=init_test_db, limpar_historico=False)

                # Contar questões depois
                with connect(init_test_db) as conn:
                    count_after = conn.execute("SELECT COUNT(*) AS c FROM questoes").fetchone()["c"]

                # Deve ter adicionado apenas 1 nova questão (a segunda, a primeira já existia)
                assert count_after == count_before + 1, f"Dedup falhou: {count_before} -> {count_after}"
            finally:
                json_path.unlink()


def test_init_db_nao_apaga_usuarios_nem_historico(init_test_db: Path):
    """init_db / migrações não apagam usuarios nem historico."""
    from modules.db import init_db, connect

    # Verificar estado inicial
    with connect(init_test_db) as conn:
        users_before = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
        hist_before = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]

    # Rodar init_db novamente (simula migração/redeploy)
    init_db(init_test_db)

    # Verificar que dados foram preservados
    with connect(init_test_db) as conn:
        users_after = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
        hist_after = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]

    assert users_after == users_before, "init_db não deve apagar usuários"
    assert hist_after == hist_before, "init_db não deve apagar histórico"


def test_importar_padrao_preserva_dados(init_test_db: Path):
    """importar_padrao com limpar_historico=False preserva dados."""
    from modules.importar_questoes import importar_padrao
    from modules.db import connect

    with connect(init_test_db) as conn:
        users_before = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
        hist_before = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]

    # Importar padrão sem limpar
    n = importar_padrao(db_path=init_test_db, regenerar_json=False, limpar_questoes=False, limpar_historico=False)

    with connect(init_test_db) as conn:
        users_after = conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"]
        hist_after = conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]

    assert users_after == users_before
    assert hist_after == hist_before
    assert n > 0
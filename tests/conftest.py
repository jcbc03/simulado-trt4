"""Configuração de fixtures para testes pytest."""
import os
import tempfile
from pathlib import Path
from typing import Generator

import pytest

# Configurar variáveis de ambiente para testes ANTES de importar módulos
os.environ.setdefault("MASTER_USER", "testmaster")
os.environ.setdefault("MASTER_PASSWORD", "testpass123")
os.environ.setdefault("GEMINI_MODEL", "gemini-3.5-flash-lite")
os.environ.setdefault("GOOGLE_API_KEY", "test-key")
os.environ.setdefault("IA_ENABLED", "0")
os.environ.setdefault("SEED_DEMO_USERS", "0")


@pytest.fixture
def temp_db() -> Generator[Path, None, None]:
    """Cria um banco SQLite temporário para testes."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = Path(f.name)
    yield db_path
    # Cleanup
    if db_path.exists():
        db_path.unlink()


@pytest.fixture
def init_test_db(temp_db: Path) -> Path:
    """Inicializa o banco com schema e dados de teste."""
    from modules.db import init_db, connect

    init_db(temp_db)

    # Inserir usuários de teste
    with connect(temp_db) as conn:
        # Master
        from modules.auth import hash_senha
        senha_hash = hash_senha("testpass123")
        conn.execute(
            """
            INSERT INTO usuarios (usuario, nome_completo, telefone, senha_hash, criado_em, ultimo_acesso, papel, ativo)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            ("master", "Master User", "11999999999", senha_hash, "2024-01-01", "2024-01-01", "master"),
        )

        # Aluno 1
        conn.execute(
            """
            INSERT INTO usuarios (usuario, nome_completo, telefone, senha_hash, criado_em, ultimo_acesso, papel, ativo, cargo_alvo)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            """,
            ("aluno1", "Aluno Um", "11988888888", senha_hash, "2024-01-01", "2024-01-01", "aluno", "Técnico Judiciário - Área Administrativa"),
        )

        # Aluno 2
        conn.execute(
            """
            INSERT INTO usuarios (usuario, nome_completo, telefone, senha_hash, criado_em, ultimo_acesso, papel, ativo)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            ("aluno2", "Aluno Dois", "11977777777", senha_hash, "2024-01-01", "2024-01-01", "aluno"),
        )

        # Questões de teste
        questoes = [
            # Cargo: Técnico Judiciário - Área Administrativa
            {
                "enunciado": "Questão 1 - Português",
                "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
                "gabarito": "A",
                "disciplina": "Língua Portuguesa",
                "topico": "Interpretação",
                "subtopico": "Interpretação",
                "dificuldade": 2,
                "ano": 2022,
                "banca": "",
                "tempo_medio_esperado": 90,
                "peso": 1,
                "prova_ref": "",
                "cargo": "Técnico Judiciário - Área Administrativa",
            },
            {
                "enunciado": "Questão 2 - Português",
                "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
                "gabarito": "B",
                "disciplina": "Língua Portuguesa",
                "topico": "Gramática",
                "subtopico": "Gramática",
                "dificuldade": 2,
                "ano": 2022,
                "banca": "",
                "tempo_medio_esperado": 90,
                "peso": 1,
                "prova_ref": "",
                "cargo": "Técnico Judiciário - Área Administrativa",
            },
            {
                "enunciado": "Questão 3 - Direito",
                "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
                "gabarito": "C",
                "disciplina": "Direito do Trabalho",
                "topico": "Jornada",
                "subtopico": "Jornada",
                "dificuldade": 3,
                "ano": 2022,
                "banca": "",
                "tempo_medio_esperado": 90,
                "peso": 2,
                "prova_ref": "",
                "cargo": "Técnico Judiciário - Área Administrativa",
            },
            # Cargo: Analista Judiciário - Área Judiciária
            {
                "enunciado": "Questão 4 - Direito Processual",
                "alt_a": "A", "alt_b": "B", "alt_c": "C", "alt_d": "D", "alt_e": "E",
                "gabarito": "D",
                "disciplina": "Direito Processual do Trabalho",
                "topico": "Recursos",
                "subtopico": "Recursos",
                "dificuldade": 3,
                "ano": 2022,
                "banca": "",
                "tempo_medio_esperado": 90,
                "peso": 2,
                "prova_ref": "",
                "cargo": "Analista Judiciário - Área Judiciária",
            },
        ]

        for q in questoes:
            conn.execute(
                """
                INSERT INTO questoes (
                    enunciado, alt_a, alt_b, alt_c, alt_d, alt_e, gabarito,
                    disciplina, topico, subtopico, dificuldade, ano, banca,
                    tempo_medio_esperado, peso, prova_ref, cargo
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    q["enunciado"], q["alt_a"], q["alt_b"], q["alt_c"], q["alt_d"], q["alt_e"],
                    q["gabarito"], q["disciplina"], q["topico"], q["subtopico"],
                    q["dificuldade"], q["ano"], q["banca"], q["tempo_medio_esperado"],
                    q["peso"], q["prova_ref"], q["cargo"],
                ),
            )

        # Histórico de teste
        conn.execute(
            """
            INSERT INTO historico (
                id_questao, resposta_usuario, correta, tempo_segundos,
                data_hora, sessao_id, modo, usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (1, "A", 1, 60, "2024-01-01T10:00:00", "sess1", "completo", 2),
        )
        conn.execute(
            """
            INSERT INTO historico (
                id_questao, resposta_usuario, correta, tempo_segundos,
                data_hora, sessao_id, modo, usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (2, "B", 1, 70, "2024-01-01T10:05:00", "sess1", "completo", 2),
        )
        conn.execute(
            """
            INSERT INTO historico (
                id_questao, resposta_usuario, correta, tempo_segundos,
                data_hora, sessao_id, modo, usuario_id
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (3, "A", 0, 80, "2024-01-01T10:10:00", "sess1", "completo", 2),
        )

        conn.commit()

    return temp_db


@pytest.fixture
def master_user(init_test_db: Path) -> dict:
    """Retorna o usuário master."""
    from modules.db import connect
    with connect(init_test_db) as conn:
        row = conn.execute("SELECT * FROM usuarios WHERE papel = 'master'").fetchone()
        return dict(row)


@pytest.fixture
def aluno_user(init_test_db: Path) -> dict:
    """Retorna o primeiro aluno."""
    from modules.db import connect
    with connect(init_test_db) as conn:
        row = conn.execute("SELECT * FROM usuarios WHERE papel = 'aluno' LIMIT 1").fetchone()
        return dict(row)


@pytest.fixture
def aluno2_user(init_test_db: Path) -> dict:
    """Retorna o segundo aluno."""
    from modules.db import connect
    with connect(init_test_db) as conn:
        rows = conn.execute("SELECT * FROM usuarios WHERE papel = 'aluno'").fetchall()
        return dict(rows[1]) if len(rows) > 1 else None
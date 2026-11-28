"""Testes de regressão do crash do Dashboard."""
from pathlib import Path
import pytest


def test_carregar_historico_sem_historico_retorna_dataframe_vazio(init_test_db: Path):
    """carregar_historico com histórico vazio retorna DataFrame vazio (não levanta AttributeError)."""
    from modules.analise import carregar_historico
    from modules.db import connect
    from modules.historico import limpar_historico

    # Limpar histórico
    limpar_historico(db_path=init_test_db)

    # Deve retornar DataFrame vazio sem erro
    df = carregar_historico(db_path=init_test_db)
    assert df.empty
    assert hasattr(df, 'columns')
    assert len(df) == 0


def test_carregar_historico_com_historico_retorna_dataframe(init_test_db: Path):
    """carregar_historico com histórico retorna DataFrame com dados."""
    from modules.analise import carregar_historico

    # O fixture já tem 3 registros de histórico para o aluno 1 (id=2)
    df = carregar_historico(db_path=init_test_db, usuario_id=2)

    assert not df.empty
    assert len(df) == 3
    assert 'id_questao' in df.columns
    assert 'resposta_usuario' in df.columns
    assert 'correta' in df.columns
    assert 'tempo_segundos' in df.columns
    assert 'disciplina' in df.columns
    assert 'topico' in df.columns


def test_carregar_historico_sem_filtro_usuario_retorna_todos(init_test_db: Path):
    """carregar_historico sem usuario_id retorna histórico de todos."""
    from modules.analise import carregar_historico

    df = carregar_historico(db_path=init_test_db)

    assert not df.empty
    assert len(df) == 3  # só o aluno 1 tem histórico no fixture
    assert 'usuario_id' in df.columns


def test_carregar_historico_sem_usuario_id_nao_levanta_attribute_error(init_test_db: Path):
    """carregar_historico não levanta AttributeError: '_SqliteConnection' object has no attribute 'cursor'."""
    from modules.analise import carregar_historico

    # Este teste verifica a correção do bug crítico
    # Antes da correção, pd.read_sql_query(conn, ...) falhava porque
    # a conexão do modules.db não tem .cursor()

    try:
        df = carregar_historico(db_path=init_test_db, usuario_id=2)
        # Se chegou aqui sem exceção, o teste passa
        assert True
    except AttributeError as e:
        if "_SqliteConnection" in str(e) or "cursor" in str(e):
            pytest.fail(f"Crash do Dashboard reproduzido: {e}")
        raise


def test_carregar_historico_colunas_esperadas(init_test_db: Path):
    """carregar_historico retorna DataFrame com todas as colunas esperadas."""
    from modules.analise import carregar_historico

    df = carregar_historico(db_path=init_test_db, usuario_id=2)

    expected_columns = {
        'id', 'id_questao', 'resposta_usuario', 'correta', 'tempo_segundos',
        'data_hora', 'sessao_id', 'modo', 'usuario_id',
        'disciplina', 'topico', 'subtopico', 'peso', 'ano', 'dificuldade',
        'tempo_medio_esperado'
    }

    actual_columns = set(df.columns)
    assert expected_columns.issubset(actual_columns), f"Colunas faltando: {expected_columns - actual_columns}"


def test_carregar_historico_usuario_sem_historico(init_test_db: Path):
    """carregar_historico para usuário sem histórico retorna DataFrame vazio."""
    from modules.analise import carregar_historico

    # Aluno 2 (id=3) não tem histórico no fixture
    df = carregar_historico(db_path=init_test_db, usuario_id=3)

    assert df.empty
    assert hasattr(df, 'columns')
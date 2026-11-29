"""Testes de montagem de simulado por cargo."""
from pathlib import Path
import pytest


def test_criar_sessao_com_cargo_alvo_filtra_correto(init_test_db: Path):
    """criar_sessao com cargo_alvo só devolve questões daquele cargo (modo revisao)."""
    from modules.simulador import criar_sessao

    # Cargo: Técnico Judiciário - Área Administrativa (tem 3 questões no fixture)
    sessao = criar_sessao(
        modo="revisao",
        quantidade=10,
        cargo="Técnico Judiciário - Área Administrativa",
        db_path=init_test_db,
    )

    # Deve ter no máximo 3 questões (o que tem no banco para esse cargo)
    assert len(sessao.questoes) <= 3

    # Todas devem ser do cargo correto
    for q in sessao.questoes:
        assert q.cargo == "Técnico Judiciário - Área Administrativa"


def test_criar_sessao_sem_cargo_alvo_usa_todas(init_test_db: Path):
    """Sem cargo_alvo, usa todas as questões (modo revisao)."""
    from modules.simulador import criar_sessao

    sessao = criar_sessao(
        modo="revisao",
        quantidade=10,
        cargo=None,
        db_path=init_test_db,
    )

    # Deve ter todas as 4 questões do fixture (ou menos se quantidade > 4)
    assert len(sessao.questoes) == 4

    # Deve ter questões de diferentes cargos
    cargos = {q.cargo for q in sessao.questoes}
    assert "Técnico Judiciário - Área Administrativa" in cargos
    assert "Analista Judiciário - Área Judiciária" in cargos


def test_criar_sessao_cargo_sem_questoes_fallback(init_test_db: Path):
    """Se não houver questões do cargo, cai no fallback para todas."""
    from modules.simulador import criar_sessao

    # Cargo que não existe no banco
    sessao = criar_sessao(
        modo="completo",
        quantidade=10,
        cargo="Cargo Inexistente",
        db_path=init_test_db,
    )

    # Deve cair no fallback e usar todas as questões
    assert len(sessao.questoes) == 4

    # Deve ter questões de diferentes cargos
    cargos = {q.cargo for q in sessao.questoes}
    assert "Técnico Judiciário - Área Administrativa" in cargos
    assert "Analista Judiciário - Área Judiciária" in cargos


def test_modo_erros_com_cargo_alvo(init_test_db: Path):
    """Modo 'erros' funciona com cargo_alvo."""
    from modules.simulador import criar_sessao

    # O aluno 1 (id=2) tem histórico nas questões 1, 2, 3 (cargo Técnico)
    # e errou a questão 3
    sessao = criar_sessao(
        modo="erros",
        quantidade=10,
        usuario_id=2,
        cargo="Técnico Judiciário - Área Administrativa",
        db_path=init_test_db,
    )

    # Deve retornar apenas questões erradas do aluno 1 nesse cargo
    # Questão 3 foi errada e é do cargo Técnico
    assert len(sessao.questoes) >= 1
    for q in sessao.questoes:
        assert q.cargo == "Técnico Judiciário - Área Administrativa"


def test_modo_erros_sem_cargo_alvo(init_test_db: Path):
    """Modo 'erros' funciona sem cargo_alvo (regressão do bug q.1=1)."""
    from modules.simulador import criar_sessao

    # Sem cargo_alvo, não deve dar erro de sintaxe SQL
    sessao = criar_sessao(
        modo="erros",
        quantidade=10,
        usuario_id=2,
        cargo=None,
        db_path=init_test_db,
    )

    # Deve funcionar sem exceção
    assert len(sessao.questoes) >= 1
    for q in sessao.questoes:
        assert q.cargo is not None


def test_listar_cargos(init_test_db: Path):
    """listar_cargos retorna cargos distintos."""
    from modules.simulador import listar_cargos

    cargos = listar_cargos(db_path=init_test_db)

    assert len(cargos) == 2
    assert "Técnico Judiciário - Área Administrativa" in cargos
    assert "Analista Judiciário - Área Judiciária" in cargos


def test_modo_disciplina_com_cargo_alvo(init_test_db: Path):
    from modules.simulador import criar_sessao

    sessao = criar_sessao(
        modo="disciplina",
        disciplina="Língua Portuguesa",
        quantidade=10,
        cargo="Técnico Judiciário - Área Administrativa",
        db_path=init_test_db,
    )

    assert len(sessao.questoes) == 2  # 2 questões de Português nesse cargo
    for q in sessao.questoes:
        assert q.disciplina == "Língua Portuguesa"
        assert q.cargo == "Técnico Judiciário - Área Administrativa"

def test_fallback_nao_usa_questoes_arquivadas(init_test_db: Path):
    """Sem questões ativas, o fallback por cargo não pode trazer questões arquivadas."""
    from modules.db import connect
    from modules.simulador import criar_sessao

    with connect(init_test_db) as conn:
        conn.execute("UPDATE questoes SET ativo = 0")
        conn.commit()
    sessao = criar_sessao(
        modo="completo",
        quantidade=10,
        cargo="Técnico Judiciário - Área Administrativa",
        db_path=init_test_db,
    )
    assert sessao.questoes == []

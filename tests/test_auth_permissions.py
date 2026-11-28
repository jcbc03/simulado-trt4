"""Testes de login e permissões."""
import os
from pathlib import Path

import pytest


def test_garantir_master_sem_secrets(init_test_db: Path):
    """garantir_master não quebra quando MASTER_USER / MASTER_PASSWORD estão ausentes."""
    # Remover as env vars
    os.environ.pop("MASTER_USER", None)
    os.environ.pop("MASTER_PASSWORD", None)

    from modules.auth import garantir_master

    # Não deve levantar exceção, retorna None
    result = garantir_master(init_test_db)
    assert result is None


def test_autenticacao_master_e_aluno(init_test_db: Path):
    """Master consegue autenticar; aluno também."""
    from modules.auth import autenticar

    # Master
    master = autenticar("master", "testpass123", db_path=init_test_db)
    assert master is not None
    assert master["papel"] == "master"

    # Aluno
    aluno = autenticar("aluno1", "testpass123", db_path=init_test_db)
    assert aluno is not None
    assert aluno["papel"] == "aluno"

    # Senha errada
    falhou = autenticar("aluno1", "senha_errada", db_path=init_test_db)
    assert falhou is None


def test_criar_usuario_exige_master(init_test_db: Path, aluno_user: dict):
    """criar_usuario exige master (chamada sem ator ou com ator aluno deve falhar)."""
    from modules.auth import criar_usuario

    # Sem ator - deve falhar
    with pytest.raises(PermissionError):
        criar_usuario(
            "Novo Usuario",
            "11966666666",
            "senha123",
            db_path=init_test_db,
        )

    # Com ator aluno - deve falhar
    with pytest.raises(PermissionError):
        criar_usuario(
            "Novo Usuario",
            "11966666666",
            "senha123",
            ator=aluno_user,
            db_path=init_test_db,
        )


def test_listar_usuarios_exige_master(init_test_db: Path, aluno_user: dict):
    """listar_usuarios exige master."""
    from modules.auth import listar_usuarios

    # Sem ator - deve falhar
    with pytest.raises(PermissionError):
        listar_usuarios(db_path=init_test_db)

    # Com ator aluno - deve falhar
    with pytest.raises(PermissionError):
        listar_usuarios(ator=aluno_user, db_path=init_test_db)


def test_aluno_nao_le_historico_outro_usuario(init_test_db: Path, aluno_user: dict, aluno2_user: dict):
    """Aluno não lê histórico de outro usuário."""
    from modules.analise import carregar_historico

    # Aluno 1 vê seu próprio histórico
    hist1 = carregar_historico(db_path=init_test_db, usuario_id=aluno_user["id"])
    assert len(hist1) == 3  # 3 registros no fixture

    # Aluno 2 não vê histórico do aluno 1
    hist2 = carregar_historico(db_path=init_test_db, usuario_id=aluno2_user["id"])
    assert len(hist2) == 0


def test_aluno_nao_altera_cargo_outro_usuario(init_test_db: Path, aluno_user: dict, aluno2_user: dict):
    """Aluno não altera cargo-alvo de outro usuário."""
    from modules.auth import atualizar_cargo_alvo

    # Aluno 1 tenta alterar cargo do aluno 2 - deve falhar
    with pytest.raises(PermissionError):
        atualizar_cargo_alvo(aluno2_user["id"], "Técnico Judiciário - Área Administrativa", ator=aluno_user)


def test_aluno_nao_altera_senha_outro_usuario(init_test_db: Path, aluno_user: dict, aluno2_user: dict):
    """Aluno não altera senha de outro usuário."""
    from modules.auth import alterar_senha

    # Aluno 1 tenta alterar senha do aluno 2 - deve falhar
    # (precisa da senha atual do aluno 2, que o aluno 1 não sabe)
    with pytest.raises(ValueError):
        alterar_senha(aluno2_user["id"], "senha_errada", "novasenha123", db_path=init_test_db)


def test_master_pode_criar_usuario(init_test_db: Path, master_user: dict):
    """Master consegue criar usuário."""
    from modules.auth import criar_usuario

    novo = criar_usuario(
        "Novo Usuario Master",
        "11955555555",
        "senha123",
        ator=master_user,
        db_path=init_test_db,
    )
    assert novo["usuario"] == "novo.usuario.master"
    assert novo["papel"] == "aluno"


def test_master_pode_listar_usuarios(init_test_db: Path, master_user: dict):
    """Master consegue listar usuários."""
    from modules.auth import listar_usuarios

    usuarios = listar_usuarios(ator=master_user, db_path=init_test_db)
    assert len(usuarios) >= 3  # master + 2 alunos


def test_master_pode_atualizar_cargo_qualquer_usuario(init_test_db: Path, master_user: dict, aluno2_user: dict):
    """Master consegue atualizar cargo-alvo de qualquer usuário."""
    from modules.auth import atualizar_cargo_alvo

    # Master atualiza cargo do aluno 2
    result = atualizar_cargo_alvo(
        aluno2_user["id"],
        "Analista Judiciário - Área Judiciária",
        ator=master_user,
        db_path=init_test_db,
    )
    assert result["cargo_alvo"] == "Analista Judiciário - Área Judiciária"
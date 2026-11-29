"""Reimportar o banco real com arquivar=True deve reativar as questões existentes."""
from __future__ import annotations

from pathlib import Path

from modules.db import connect, count_questoes
from modules.importar_questoes import JSON_PADRAO, importar_json

TEC_ADM = "Técnico Judiciário - Área Administrativa"


def _ativas(db: Path, cargo: str | None = None) -> int:
    with connect(db) as conn:
        if cargo:
            row = conn.execute(
                "SELECT COUNT(*) AS c FROM questoes WHERE ativo = 1 AND cargo = ?", (cargo,)
            ).fetchone()
        else:
            row = conn.execute("SELECT COUNT(*) AS c FROM questoes WHERE ativo = 1").fetchone()
    return int(row["c"])


def _total(db: Path) -> int:
    with connect(db) as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM questoes").fetchone()["c"])


def test_reimportar_arquivar_em_banco_populado_reativa(temp_db: Path):
    n1 = importar_json(JSON_PADRAO, db_path=temp_db)
    total1 = _total(temp_db)
    assert n1 > 0
    assert _ativas(temp_db, TEC_ADM) == 212

    # Simula o estado quebrado em produção: tudo arquivado.
    with connect(temp_db) as conn:
        conn.execute("UPDATE questoes SET ativo = 0")
        conn.commit()
    assert _ativas(temp_db) == 0

    n2 = importar_json(JSON_PADRAO, db_path=temp_db, arquivar=True)
    assert n2 == n1
    assert _ativas(temp_db) == n1
    assert _ativas(temp_db, TEC_ADM) == 212
    assert _total(temp_db) == total1  # sem duplicar
    assert count_questoes(temp_db) == n1  # cache invalidado


def test_reimportar_duas_vezes_idempotente(temp_db: Path):
    n1 = importar_json(JSON_PADRAO, db_path=temp_db, arquivar=True)
    n2 = importar_json(JSON_PADRAO, db_path=temp_db, arquivar=True)
    assert n1 == n2 > 0
    assert _ativas(temp_db, TEC_ADM) == 212

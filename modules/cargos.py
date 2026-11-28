"""Módulo para gerenciar cargos-alvo dos usuários."""
from __future__ import annotations

from modules.db import connect

CARGO_PADRAO = "Técnico Judiciário - Área Administrativa"


def listar_cargos(db_path=None) -> list[dict]:
    """Cargos presentes no banco ativo, com contagem de questoes e anos (padrão primeiro)."""
    with connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT cargo, COUNT(*) AS n,
                   SUM(peso = 1) AS gerais, SUM(peso = 2) AS especificas,
                   GROUP_CONCAT(DISTINCT ano) AS anos
            FROM questoes
            WHERE ativo = 1 AND cargo IS NOT NULL
            GROUP BY cargo
            """
        ).fetchall()
    out = [dict(r) for r in rows]
    out.sort(key=lambda r: (r["cargo"] != CARGO_PADRAO, r["cargo"]))
    return out


def obter_cargo_alvo(usuario_id: int, db_path=None) -> str:
    with connect(db_path) as conn:
        r = conn.execute("SELECT cargo_alvo FROM usuarios WHERE id = ?", (int(usuario_id),)).fetchone()
        atual = r["cargo_alvo"] if r and r["cargo_alvo"] else CARGO_PADRAO
        existe = conn.execute(
            "SELECT 1 FROM questoes WHERE ativo = 1 AND cargo = ? LIMIT 1", (atual,)
        ).fetchone()
    return atual if existe else CARGO_PADRAO


def definir_cargo_alvo(usuario_id: int, cargo: str, db_path=None) -> None:
    with connect(db_path) as conn:
        ok = conn.execute(
            "SELECT 1 FROM questoes WHERE ativo = 1 AND cargo = ? LIMIT 1", (cargo,)
        ).fetchone()
        if not ok:
            raise ValueError("cargo inexistente no banco")
        conn.execute("UPDATE usuarios SET cargo_alvo = ? WHERE id = ?", (cargo, int(usuario_id)))
        conn.commit()
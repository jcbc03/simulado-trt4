from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "trt4.db"
SCHEMA = DATA / "schema.sql"


def connect(db_path: Path | None = None) -> sqlite3.Connection:
    path = db_path or DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    # Conexões curtas por chamada; timeout/WAL evitam lock sob reruns do Streamlit.
    conn = sqlite3.connect(str(path), timeout=30.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
    except Exception:
        conn.close()
        raise
    return conn


def _colunas(conn: sqlite3.Connection, tabela: str) -> set[str]:
    return {r["name"] for r in conn.execute(f"PRAGMA table_info({tabela})")}


def _migrar(conn: sqlite3.Connection) -> None:
    """Migra bancos criados antes do login (coluna usuario_id ausente)."""
    if "historico" in {
        r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }:
        if "usuario_id" not in _colunas(conn, "historico"):
            conn.execute("ALTER TABLE historico ADD COLUMN usuario_id INTEGER")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_historico_usuario ON historico(usuario_id)"
        )

    # Bancos anteriores à recuperação de senha não têm as colunas de segurança.
    if "usuarios" in {
        r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }:
        cols = _colunas(conn, "usuarios")
        if "pergunta_seguranca" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pergunta_seguranca TEXT")
        if "resposta_hash" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN resposta_hash TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_telefone ON usuarios(telefone)"
        )


def init_db(db_path: Path | None = None) -> Path:
    path = db_path or DB_PATH
    schema = SCHEMA.read_text(encoding="utf-8")
    with connect(path) as conn:
        conn.executescript(schema)
        _migrar(conn)
        conn.commit()
    return path


def count_questoes(db_path: Path | None = None) -> int:
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name='questoes'"
        ).fetchone()
        if not row or row["n"] == 0:
            return 0
        return int(conn.execute("SELECT COUNT(*) AS c FROM questoes").fetchone()["c"])

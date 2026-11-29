"""Camada de banco: Postgres (DATABASE_URL) ou SQLite local.

Quando há `DATABASE_URL` (env ou st.secrets), usa SQLAlchemy + psycopg.
Sem URL, mantém o SQLite em data/trt4.db (desenvolvimento / desktop).
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator, Sequence

from modules.config import valor

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
DB_PATH = DATA / "trt4.db"
SCHEMA = DATA / "schema.sql"

_engine = None
_backend: str | None = None  # "postgres" | "sqlite"


class Row(dict):
    """Linha com acesso por nome (como sqlite3.Row)."""

    def keys(self):  # type: ignore[override]
        return super().keys()


class CursorResult:
    def __init__(
        self,
        rows: list[Row] | None = None,
        *,
        lastrowid: int | None = None,
        rowcount: int = -1,
    ) -> None:
        self._rows = rows or []
        self._i = 0
        self.lastrowid = lastrowid
        self.rowcount = rowcount

    def fetchone(self) -> Row | None:
        if self._i >= len(self._rows):
            return None
        row = self._rows[self._i]
        self._i += 1
        return row

    def fetchall(self) -> list[Row]:
        rest = self._rows[self._i :]
        self._i = len(self._rows)
        return rest

    def __iter__(self):
        return iter(self.fetchall())


def database_url() -> str:
    return valor("DATABASE_URL")


def backend() -> str:
    global _backend
    if _backend is None:
        _backend = "postgres" if database_url() else "sqlite"
    return _backend


def usando_postgres() -> bool:
    return backend() == "postgres"


def descricao_banco() -> dict[str, Any]:
    """Diagnóstico seguro (sem senha) para a tela de administração."""
    if usando_postgres():
        url = database_url()
        mascarada = re.sub(r"://([^:/@]+):([^@]+)@", r"://\1:***@", url)
        return {
            "tipo": "postgres",
            "url": mascarada,
            "caminho": None,
            "persistente": True,
        }
    return {
        "tipo": "sqlite",
        "url": None,
        "caminho": str(DB_PATH.resolve()),
        "persistente": False,
    }


def _normalizar_url(url: str) -> str:
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://") :]
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    if url.startswith("postgresql+psycopg2://"):
        return "postgresql+psycopg://" + url[len("postgresql+psycopg2://") :]
    return url


def _get_engine():
    global _engine
    if _engine is not None:
        return _engine
    from sqlalchemy import create_engine

    url = _normalizar_url(database_url())
    _engine = create_engine(url, pool_pre_ping=True, pool_size=2, max_overflow=2)
    return _engine


def _adapt_sql(sql: str) -> str:
    """Ajustes mínimos SQLite → Postgres (placeholders e INSERT OR IGNORE)."""
    if not usando_postgres():
        return sql
    out = sql
    # INSERT OR IGNORE INTO t (...) VALUES (...) → ON CONFLICT DO NOTHING
    if re.search(r"(?i)INSERT\s+OR\s+IGNORE\s+INTO", out):
        out = re.sub(r"(?i)INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", out)
        if "ON CONFLICT" not in out.upper():
            out = out.rstrip().rstrip(";") + " ON CONFLICT DO NOTHING"
    # ? → %(p0)s, %(p1)s ... via bind later; keep ? and convert in execute
    return out


def _bind_params(sql: str, params: Sequence[Any] | None) -> tuple[str, dict[str, Any] | tuple | None]:
    if not usando_postgres():
        return sql, params
    if params is None:
        return sql, None
    if isinstance(params, dict):
        return sql, params
    nomes: dict[str, Any] = {}
    i = 0

    def _sub(_: re.Match[str]) -> str:
        nonlocal i
        chave = f"p{i}"
        nomes[chave] = params[i]
        i += 1
        return f":{chave}"

    convertido = re.sub(r"\?", _sub, sql)
    if i != len(params):
        raise ValueError(f"Placeholders ({i}) != params ({len(params)})")
    return convertido, nomes


class _PgConnection:
    """Fachada compatível com o uso atual de sqlite3 (execute/commit/lastrowid)."""

    def __init__(self, sa_conn: Any) -> None:
        self._conn = sa_conn
        self.lastrowid: int | None = None

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> CursorResult:
        from sqlalchemy import text

        adaptado = _adapt_sql(sql)
        sql2, bind = _bind_params(adaptado, params)
        result = self._conn.execute(text(sql2), bind or {})
        self.lastrowid = None
        if result.returns_rows:
            cols = list(result.keys())
            rows = [Row(dict(zip(cols, row))) for row in result.fetchall()]
            return CursorResult(rows, rowcount=result.rowcount)
        # INSERT sem RETURNING: tenta lastval quando houver id serial
        try:
            if re.match(r"(?i)^\s*INSERT\s+", sql):
                got = self._conn.execute(text("SELECT lastval() AS id"))
                row = got.fetchone()
                if row is not None:
                    self.lastrowid = int(row[0])
        except Exception:
            self.lastrowid = None
        return CursorResult([], lastrowid=self.lastrowid, rowcount=result.rowcount)

    def executemany(self, sql: str, seq_of_params: Sequence[Sequence[Any]]) -> CursorResult:
        """Executa em lote (uma chamada ao driver), evitando uma ida ao banco por linha."""
        from sqlalchemy import text

        lista = list(seq_of_params)
        if not lista:
            return CursorResult([], rowcount=0)
        adaptado = _adapt_sql(sql)
        sql2 = adaptado
        binds: list[Any] = []
        for params in lista:
            sql2, bind = _bind_params(adaptado, params)
            binds.append(bind or {})
        result = self._conn.execute(text(sql2), binds)
        self.lastrowid = None
        return CursorResult([], rowcount=max(result.rowcount or 0, 0))

    def executescript(self, script: str) -> None:
        raise RuntimeError("executescript só no SQLite; use init_db() para Postgres")

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "_PgConnection":
        return self

    def __exit__(self, *exc: Any) -> None:
        if exc[0] is None:
            try:
                self.commit()
            except Exception:
                pass
        self.close()


class _SqliteConnection:
    """Encapsula sqlite3 mantendo a mesma fachada."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        self.lastrowid: int | None = None

    def execute(self, sql: str, params: Sequence[Any] | None = None) -> CursorResult:
        cur = self._conn.execute(sql, params or ())
        self.lastrowid = cur.lastrowid
        if cur.description:
            cols = [d[0] for d in cur.description]
            rows = [Row(dict(zip(cols, row))) for row in cur.fetchall()]
            return CursorResult(rows, lastrowid=self.lastrowid, rowcount=cur.rowcount)
        return CursorResult([], lastrowid=self.lastrowid, rowcount=cur.rowcount)

    def executemany(self, sql: str, seq_of_params: Sequence[Sequence[Any]]) -> CursorResult:
        cur = self._conn.executemany(sql, seq_of_params)
        self.lastrowid = cur.lastrowid
        return CursorResult([], lastrowid=self.lastrowid, rowcount=cur.rowcount)

    def executescript(self, script: str) -> None:
        self._conn.executescript(script)

    def commit(self) -> None:
        self._conn.commit()

    def close(self) -> None:
        self._conn.close()

    @property
    def raw(self) -> sqlite3.Connection:
        return self._conn

    def __enter__(self) -> "_SqliteConnection":
        return self

    def __exit__(self, *exc: Any) -> None:
        if exc[0] is None:
            try:
                self.commit()
            except Exception:
                pass
        self.close()


def connect(db_path: Path | None = None) -> Any:
    if usando_postgres():
        if db_path is not None:
            # Caminho explícito força SQLite (testes / scripts locais).
            return _connect_sqlite(db_path)
        sa = _get_engine().connect()
        return _PgConnection(sa)
    return _connect_sqlite(db_path or DB_PATH)


def _connect_sqlite(path: Path) -> _SqliteConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=30.0)
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA journal_mode = WAL")
    except Exception:
        conn.close()
        raise
    return _SqliteConnection(conn)


def _tabelas(conn: Any) -> set[str]:
    if usando_postgres() and not isinstance(conn, _SqliteConnection):
        rows = conn.execute(
            """
            SELECT table_name AS name FROM information_schema.tables
            WHERE table_schema = 'public'
            """
        ).fetchall()
        return {str(r["name"]) for r in rows}
    rows = conn.execute(
        "SELECT name FROM sqlite_master WHERE type='table'"
    ).fetchall()
    return {str(r["name"]) for r in rows}


def _colunas_safe(conn: Any, tabela: str) -> set[str]:
    if usando_postgres() and not isinstance(conn, _SqliteConnection):
        rows = conn.execute(
            """
            SELECT column_name AS name FROM information_schema.columns
            WHERE table_schema = 'public' AND lower(table_name) = lower(?)
            """,
            (tabela,),
        ).fetchall()
        return {str(r["name"]) for r in rows}
    rows = conn.execute(f"PRAGMA table_info({tabela})").fetchall()
    return {str(r["name"]) for r in rows}


def _schema_sqlite(conn: Any) -> None:
    schema = SCHEMA.read_text(encoding="utf-8")
    conn.executescript(schema)


def _schema_postgres(conn: Any) -> None:
    """Fase 1: CREATE TABLE IF NOT EXISTS de todas as tabelas (sem índices)."""
    stmts = [
        """
        CREATE TABLE IF NOT EXISTS topicos (
            id SERIAL PRIMARY KEY,
            nome TEXT NOT NULL UNIQUE,
            pai TEXT,
            peso_edital DOUBLE PRECISION DEFAULT 1.0
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS questoes (
            id SERIAL PRIMARY KEY,
            enunciado TEXT NOT NULL,
            alt_a TEXT NOT NULL,
            alt_b TEXT NOT NULL,
            alt_c TEXT NOT NULL,
            alt_d TEXT NOT NULL,
            alt_e TEXT NOT NULL,
            gabarito TEXT NOT NULL CHECK (gabarito IN ('A','B','C','D','E')),
            disciplina TEXT NOT NULL,
            topico TEXT NOT NULL,
            subtopico TEXT,
            dificuldade INTEGER DEFAULT 2 CHECK (dificuldade BETWEEN 1 AND 5),
            ano INTEGER,
            banca TEXT DEFAULT '',
            tempo_medio_esperado INTEGER DEFAULT 90,
            peso INTEGER DEFAULT 1 CHECK (peso IN (1, 2)),
            prova_ref TEXT,
            cargo TEXT DEFAULT 'Técnico Judiciário - Área Administrativa',
            orgao TEXT,
            numero_questao INTEGER,
            caderno_tipo INTEGER,
            codigo_caderno TEXT,
            prova_id TEXT,
            bloco TEXT,
            grupo_id TEXT,
            desatualizada INTEGER NOT NULL DEFAULT 0,
            desatualizada_motivo TEXT,
            gabarito_fonte TEXT,
            alt_html INTEGER NOT NULL DEFAULT 0,
            ativo INTEGER NOT NULL DEFAULT 1
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS usuarios (
            id SERIAL PRIMARY KEY,
            usuario TEXT NOT NULL UNIQUE,
            nome_completo TEXT NOT NULL,
            telefone TEXT NOT NULL UNIQUE,
            senha_hash TEXT NOT NULL,
            criado_em TEXT NOT NULL,
            ultimo_acesso TEXT,
            ativo INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1)),
            pergunta_seguranca TEXT,
            resposta_hash TEXT,
            papel TEXT NOT NULL DEFAULT 'aluno' CHECK (papel IN ('master', 'aluno')),
            cargo_alvo TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS historico (
            id SERIAL PRIMARY KEY,
            id_questao INTEGER NOT NULL,
            resposta_usuario TEXT,
            correta INTEGER NOT NULL CHECK (correta IN (0, 1)),
            tempo_segundos DOUBLE PRECISION NOT NULL DEFAULT 0,
            data_hora TEXT NOT NULL,
            sessao_id TEXT,
            modo TEXT,
            usuario_id INTEGER,
            FOREIGN KEY (id_questao) REFERENCES questoes(id),
            FOREIGN KEY (usuario_id) REFERENCES usuarios(id)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ia_cache (
            chave TEXT PRIMARY KEY,
            tipo TEXT NOT NULL,
            modelo TEXT,
            conteudo TEXT NOT NULL,
            criado_em TEXT NOT NULL
        )
        """,
    ]
    for stmt in stmts:
        conn.execute(stmt)


def _criar_indices_postgres(conn: Any) -> None:
    """Fase 3: Cria índices DEPOIS que todas as colunas existirem."""
    indices = [
        "CREATE INDEX IF NOT EXISTS idx_questoes_disciplina ON questoes(disciplina)",
        "CREATE INDEX IF NOT EXISTS idx_questoes_ano ON questoes(ano)",
        "CREATE INDEX IF NOT EXISTS idx_questoes_cargo ON questoes(cargo, ativo)",
        "CREATE INDEX IF NOT EXISTS idx_questoes_grupo ON questoes(grupo_id)",
        "CREATE INDEX IF NOT EXISTS idx_historico_questao ON historico(id_questao)",
        "CREATE INDEX IF NOT EXISTS idx_historico_sessao ON historico(sessao_id)",
        "CREATE INDEX IF NOT EXISTS idx_historico_usuario ON historico(usuario_id)",
        "CREATE INDEX IF NOT EXISTS idx_ia_cache_tipo ON ia_cache(tipo)",
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_telefone ON usuarios(telefone)",
    ]
    for stmt in indices:
        conn.execute(stmt)


def _migrar_colunas_postgres(conn: Any) -> None:
    """Fase 2: Colunas faltantes em tabelas já existentes (schema antigo do Postgres).

    DEVE rodar ANTES de qualquer CREATE INDEX que referencie essas colunas.
    Usa ALTER TABLE ... ADD COLUMN IF NOT EXISTS para ser idempotente.
    """
    tabelas = _tabelas(conn)

    # Colunas faltantes em questoes
    if "questoes" in tabelas:
        cols = _colunas_safe(conn, "questoes")
        colunas_questoes = {
            "orgao": "TEXT",
            "numero_questao": "INTEGER",
            "caderno_tipo": "INTEGER",
            "codigo_caderno": "TEXT",
            "prova_id": "TEXT",
            "bloco": "TEXT",
            "grupo_id": "TEXT",
            "desatualizada": "INTEGER NOT NULL DEFAULT 0",
            "desatualizada_motivo": "TEXT",
            "gabarito_fonte": "TEXT",
            "alt_html": "INTEGER NOT NULL DEFAULT 0",
            "ativo": "INTEGER NOT NULL DEFAULT 1",
            "cargo": "TEXT DEFAULT 'Técnico Judiciário - Área Administrativa'",
            "ano": "INTEGER",
            "disciplina": "TEXT NOT NULL DEFAULT ''",
        }
        for nome, tipo in colunas_questoes.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE questoes ADD COLUMN IF NOT EXISTS {nome} {tipo}")

    # Colunas faltantes em usuarios
    if "usuarios" in tabelas:
        cols = _colunas_safe(conn, "usuarios")
        colunas_usuarios = {
            "ativo": "INTEGER NOT NULL DEFAULT 1 CHECK (ativo IN (0, 1))",
            "cargo_alvo": "TEXT",
            "pergunta_seguranca": "TEXT",
            "resposta_hash": "TEXT",
            "papel": "TEXT DEFAULT 'aluno' CHECK (papel IN ('master', 'aluno'))",
        }
        for nome, tipo in colunas_usuarios.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS {nome} {tipo}")

    # Colunas faltantes em historico
    if "historico" in tabelas:
        cols = _colunas_safe(conn, "historico")
        colunas_historico = {
            "usuario_id": "INTEGER",
            "sessao_id": "TEXT",
        }
        for nome, tipo in colunas_historico.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE historico ADD COLUMN IF NOT EXISTS {nome} {tipo}")


QUESTOES_COLS_NOVAS = {
    "orgao": "TEXT",
    "numero_questao": "INTEGER",
    "caderno_tipo": "INTEGER",
    "codigo_caderno": "TEXT",
    "prova_id": "TEXT",
    "bloco": "TEXT",
    "grupo_id": "TEXT",
    "desatualizada": "INTEGER NOT NULL DEFAULT 0",
    "desatualizada_motivo": "TEXT",
    "gabarito_fonte": "TEXT",
    "alt_html": "INTEGER NOT NULL DEFAULT 0",
    "ativo": "INTEGER NOT NULL DEFAULT 1",
}


def _migrar_banco_real(conn: Any) -> None:
    """Colunas do banco real TRT4, ativo (arquivamento) e cargo_alvo do usuario.

    Índices agora são criados em _criar_indices_postgres (Fase 3).
    """
    tabelas = _tabelas(conn)
    if "questoes" in tabelas:
        cols = _colunas_safe(conn, "questoes")
        for nome, tipo in QUESTOES_COLS_NOVAS.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE questoes ADD COLUMN IF NOT EXISTS {nome} {tipo}")
    if "usuarios" in tabelas and "cargo_alvo" not in _colunas_safe(conn, "usuarios"):
        conn.execute(
            "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS cargo_alvo TEXT "
            "DEFAULT 'Técnico Judiciário - Área Administrativa'"
        )


def _migrar(conn: Any) -> None:
    """Migrações idempotentes — nunca apaga usuários nem histórico.

    Índices são criados em _criar_indices_postgres (Fase 3).
    """
    tabelas = _tabelas(conn)
    if "historico" in tabelas:
        cols = _colunas_safe(conn, "historico")
        if "usuario_id" not in cols:
            conn.execute("ALTER TABLE historico ADD COLUMN IF NOT EXISTS usuario_id INTEGER")
        # idx_historico_usuario criado em _criar_indices_postgres

    if "questoes" in tabelas:
        cols = _colunas_safe(conn, "questoes")
        if "cargo" not in cols:
            conn.execute("ALTER TABLE questoes ADD COLUMN IF NOT EXISTS cargo TEXT DEFAULT ''")

    if "usuarios" in tabelas:
        cols = _colunas_safe(conn, "usuarios")
        if "pergunta_seguranca" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS pergunta_seguranca TEXT")
        if "resposta_hash" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS resposta_hash TEXT")
        if "papel" not in cols:
            conn.execute(
                "ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS papel TEXT NOT NULL DEFAULT 'aluno'"
            )
            # Usuários já existentes (ex.: Janaína) viram aluno e mantêm senha/histórico.
            conn.execute(
                "UPDATE usuarios SET papel = 'aluno' WHERE papel IS NULL OR papel = ''"
            )
        if "cargo_alvo" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN IF NOT EXISTS cargo_alvo TEXT")
        # idx_usuarios_telefone criado em _criar_indices_postgres

    _migrar_banco_real(conn)


def init_db(db_path: Path | None = None) -> Path | str:
    """Cria schema se faltar e aplica migrações. Não apaga dados."""
    if db_path is not None or not usando_postgres():
        path = db_path or DB_PATH
        with connect(path) as conn:
            _schema_sqlite(conn)
            # Força backend sqlite temporário na migração deste path
            _migrar_sqlite(conn)
            conn.commit()
        return path

    with connect() as conn:
        # Fase 1: CREATE TABLE IF NOT EXISTS
        _schema_postgres(conn)
        # Fase 2: ADD COLUMN IF NOT EXISTS para colunas faltantes
        _migrar_colunas_postgres(conn)
        # Fase 3: CREATE INDEX IF NOT EXISTS (depois que todas as colunas existirem)
        _criar_indices_postgres(conn)
        # Fase 4: Outras migrações (dados, constraints, etc.)
        _migrar(conn)
        conn.commit()
    return database_url()


def _migrar_sqlite(conn: Any) -> None:
    """Migração SQLite (inclui path explícito em testes)."""
    tabelas = {
        str(r["name"])
        for r in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    if "historico" in tabelas:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(historico)").fetchall()}
        if "usuario_id" not in cols:
            conn.execute("ALTER TABLE historico ADD COLUMN usuario_id INTEGER")
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_historico_usuario ON historico(usuario_id)"
        )
    if "questoes" in tabelas:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(questoes)").fetchall()}
        if "cargo" not in cols:
            conn.execute("ALTER TABLE questoes ADD COLUMN cargo TEXT DEFAULT ''")
        # Novas colunas do banco real
        for nome, tipo in QUESTOES_COLS_NOVAS.items():
            if nome not in cols:
                conn.execute(f"ALTER TABLE questoes ADD COLUMN {nome} {tipo}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_questoes_cargo ON questoes(cargo, ativo)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_questoes_grupo ON questoes(grupo_id)")
    if "usuarios" in tabelas:
        cols = {str(r["name"]) for r in conn.execute("PRAGMA table_info(usuarios)").fetchall()}
        if "pergunta_seguranca" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN pergunta_seguranca TEXT")
        if "resposta_hash" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN resposta_hash TEXT")
        if "papel" not in cols:
            conn.execute(
                "ALTER TABLE usuarios ADD COLUMN papel TEXT NOT NULL DEFAULT 'aluno'"
            )
            conn.execute(
                "UPDATE usuarios SET papel = 'aluno' WHERE papel IS NULL OR papel = ''"
            )
        if "cargo_alvo" not in cols:
            conn.execute("ALTER TABLE usuarios ADD COLUMN cargo_alvo TEXT")
        conn.execute(
            "CREATE UNIQUE INDEX IF NOT EXISTS idx_usuarios_telefone ON usuarios(telefone)"
        )


def count_questoes(db_path: Path | None = None) -> int:
    # Cache simples por sessão para evitar consultas repetidas na sidebar
    cache_key = str(db_path) if db_path is not None else ("postgres" if usando_postgres() else "sqlite_default")
    if hasattr(count_questoes, "_cache") and cache_key in count_questoes._cache:
        return count_questoes._cache[cache_key]

    with connect(db_path) as conn:
        if (db_path is not None) or not usando_postgres():
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM sqlite_master WHERE type='table' AND name='questoes'"
            ).fetchone()
            if not row or int(row["n"]) == 0:
                result = 0
            else:
                result = int(conn.execute("SELECT COUNT(*) AS c FROM questoes WHERE ativo = 1").fetchone()["c"])
        else:
            if "questoes" not in _tabelas(conn):
                result = 0
            else:
                result = int(conn.execute("SELECT COUNT(*) AS c FROM questoes WHERE ativo = 1").fetchone()["c"])

    if not hasattr(count_questoes, "_cache"):
        count_questoes._cache = {}
    count_questoes._cache[cache_key] = result
    return result


def invalidate_count_questoes_cache() -> None:
    """Invalida o cache de contagem de questões (útil após importação)."""
    if hasattr(count_questoes, "_cache"):
        count_questoes._cache.clear()


def read_sql(sql: str, params: Sequence[Any] | None = None, db_path: Path | None = None):
    """DataFrame a partir de SELECT — funciona nos dois backends."""
    import pandas as pd

    with connect(db_path) as conn:
        cur = conn.execute(sql, params)
        rows = cur.fetchall()
        if not rows:
            # tenta descobrir colunas com LIMIT 0
            return pd.DataFrame()
        return pd.DataFrame([dict(r) for r in rows])


def insert_ignore_sql(table: str, columns: str, placeholders: str, conflict_column: str) -> str:
    if usando_postgres():
        return (
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders}) "
            f"ON CONFLICT ({conflict_column}) DO NOTHING"
        )
    return f"INSERT OR IGNORE INTO {table} ({columns}) VALUES ({placeholders})"


def migrar_sqlite_para_postgres(sqlite_path: Path | str | None = None) -> dict[str, int]:
    """Migra usuários e histórico de SQLite para PostgreSQL.

    Requer DATABASE_URL configurado (PostgreSQL).
    Não apaga dados no PostgreSQL; usa INSERT ON CONFLICT DO NOTHING.
    Retorna contagem de usuários e registros de histórico migrados.
    """
    if not usando_postgres():
        raise RuntimeError("DATABASE_URL não configurado; não está usando PostgreSQL.")

    sqlite_path = Path(sqlite_path) if sqlite_path else DB_PATH
    if not sqlite_path.exists():
        raise FileNotFoundError(f"Banco SQLite não encontrado: {sqlite_path}")

    # Conectar no SQLite
    sqlite_conn = sqlite3.connect(str(sqlite_path))
    sqlite_conn.row_factory = sqlite3.Row

    try:
        # Buscar usuários do SQLite
        usuarios_rows = sqlite_conn.execute(
            "SELECT * FROM usuarios"
        ).fetchall()

        # Buscar histórico do SQLite
        historico_rows = sqlite_conn.execute(
            "SELECT * FROM historico"
        ).fetchall()

        usuarios_migrados = 0
        historico_migrados = 0

        with connect() as pg_conn:
            # Migrar usuários
            for row in usuarios_rows:
                d = dict(row)
                # Verificar se já existe pelo telefone (único)
                existe = pg_conn.execute(
                    "SELECT 1 FROM usuarios WHERE telefone = ?", (d["telefone"],)
                ).fetchone()
                if existe:
                    continue
                # Inserir usuário
                cols = [
                    "usuario", "nome_completo", "telefone", "senha_hash",
                    "criado_em", "ultimo_acesso", "ativo",
                    "pergunta_seguranca", "resposta_hash", "papel"
                ]
                vals = [
                    d.get("usuario"), d.get("nome_completo"), d.get("telefone"),
                    d.get("senha_hash"), d.get("criado_em"), d.get("ultimo_acesso"),
                    d.get("ativo", 1), d.get("pergunta_seguranca"),
                    d.get("resposta_hash"), d.get("papel", "aluno")
                ]
                placeholders = ", ".join(["?"] * len(cols))
                sql = insert_ignore_sql("usuarios", ", ".join(cols), placeholders, "telefone")
                pg_conn.execute(sql, tuple(vals))
                usuarios_migrados += 1

            # Migrar histórico
            for row in historico_rows:
                d = dict(row)
                cols = [
                    "id_questao", "resposta_usuario", "correta", "tempo_segundos",
                    "data_hora", "sessao_id", "modo", "usuario_id"
                ]
                vals = [d.get(c) for c in cols]
                placeholders = ", ".join(["?"] * len(cols))
                # Para histórico, não há coluna única óbvia, então usamos INSERT normal
                # mas verificamos se já existe pela combinação id_questao + usuario_id + data_hora
                existe = pg_conn.execute(
                    "SELECT 1 FROM historico WHERE id_questao = ? AND usuario_id = ? AND data_hora = ?",
                    (d.get("id_questao"), d.get("usuario_id"), d.get("data_hora"))
                ).fetchone()
                if not existe:
                    sql = f"INSERT INTO historico ({', '.join(cols)}) VALUES ({placeholders})"
                    pg_conn.execute(sql, tuple(vals))
                    historico_migrados += 1

            pg_conn.commit()

        return {
            "usuarios": usuarios_migrados,
            "historico": historico_migrados,
        }
    finally:
        sqlite_conn.close()

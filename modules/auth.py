"""Autenticação: cadastro (só master), login e usuários iniciais.

Senhas nunca são gravadas em texto puro: usamos PBKDF2-HMAC-SHA256 com salt
aleatório por usuário. O login aceita usuário, telefone ou nome completo.
Papéis: master (administração) e aluno.
"""
from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from modules.config import ligado, valor
from modules.db import connect

PAPEIS = ("master", "aluno")
PAPEL_MASTER = "master"
PAPEL_ALUNO = "aluno"

ITERACOES = 260_000
SENHA_MIN = 6
NOME_MIN = 5

# Perguntas de segurança para recuperação de senha offline.
PERGUNTAS_SEGURANCA: list[str] = [
    "Qual foi o nome do seu primeiro animal de estimação?",
    "Qual é o nome da sua mãe?",
    "Em que cidade você nasceu?",
    "Qual foi o nome da sua primeira escola?",
    "Qual é o seu time do coração?",
]

# Login de demonstração — troque as senhas na primeira oportunidade.
SENHA_PADRAO_DEMO = "simulado123"
RESPOSTA_PADRAO_DEMO = "rex"
USUARIOS_INICIAIS: list[tuple[str, str, str]] = [
    ("ana.souza", "Ana Beatriz Souza", "51998124477"),
    ("bruno.lima", "Bruno Carvalho Lima", "51997452210"),
    ("carla.mendes", "Carla Regina Mendes", "51996338801"),
    ("diego.rocha", "Diego Fontana Rocha", "54995103344"),
    ("elisa.prado", "Elisa Martins Prado", "51994227766"),
    ("fabio.nunes", "Fábio Nunes Teixeira", "53993881199"),
    ("gabriela.dias", "Gabriela Dias Moreira", "51992776622"),
    ("heitor.vasques", "Heitor Vasques Almeida", "55991554040"),
    ("isabel.freitas", "Isabel Freitas Cardoso", "51990449876"),
    ("joao.pereira", "João Pedro Pereira", "51989335511"),
]


# ——— Senha ———

def hash_senha(senha: str, *, iteracoes: int = ITERACOES) -> str:
    salt = secrets.token_bytes(16)
    dk = hashlib.pbkdf2_hmac("sha256", senha.encode("utf-8"), salt, iteracoes)
    return f"pbkdf2_sha256${iteracoes}${salt.hex()}${dk.hex()}"


def verificar_senha(senha: str, armazenado: str) -> bool:
    try:
        algoritmo, iteracoes, salt_hex, hash_hex = armazenado.split("$")
        if algoritmo != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256", senha.encode("utf-8"), bytes.fromhex(salt_hex), int(iteracoes)
        )
    except (ValueError, AttributeError):
        return False
    return hmac.compare_digest(dk.hex(), hash_hex)


# ——— Normalização / validação ———

def _sem_acento(texto: str) -> str:
    nfkd = unicodedata.normalize("NFKD", texto)
    return "".join(c for c in nfkd if not unicodedata.combining(c))


def normalizar_telefone(telefone: str) -> str:
    """Devolve só os dígitos, sem o DDI 55. Ex.: '(51) 99812-4477' -> '51998124477'."""
    digitos = re.sub(r"\D", "", telefone or "")
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) not in (10, 11):
        raise ValueError("Telefone inválido: informe DDD + número (10 ou 11 dígitos).")
    if len(set(digitos)) == 1:
        raise ValueError("Telefone inválido.")
    return digitos


def formatar_telefone(telefone: str) -> str:
    d = re.sub(r"\D", "", telefone or "")
    if len(d) == 11:
        return f"({d[:2]}) {d[2:7]}-{d[7:]}"
    if len(d) == 10:
        return f"({d[:2]}) {d[2:6]}-{d[6:]}"
    return telefone or ""


def validar_nome(nome: str) -> str:
    limpo = " ".join((nome or "").split())
    if len(limpo) < NOME_MIN:
        raise ValueError("Informe o nome completo.")
    if len(limpo.split()) < 2:
        raise ValueError("Informe nome e sobrenome.")
    if not re.search(r"[A-Za-zÀ-ÿ]", limpo):
        raise ValueError("Nome inválido.")
    return limpo


def validar_senha(senha: str) -> str:
    if len(senha or "") < SENHA_MIN:
        raise ValueError(f"A senha precisa ter pelo menos {SENHA_MIN} caracteres.")
    return senha


def normalizar_resposta(texto: str) -> str:
    """Compara respostas sem caixa, acento ou espaço sobrando."""
    limpo = " ".join((texto or "").split()).casefold()
    return _sem_acento(limpo)


def validar_resposta(resposta: str) -> str:
    if len(normalizar_resposta(resposta)) < 2:
        raise ValueError("Informe uma resposta com pelo menos 2 caracteres.")
    return resposta


def _slug_usuario(nome: str) -> str:
    base = _sem_acento(nome).lower()
    base = re.sub(r"[^a-z0-9]+", ".", base).strip(".")
    return base or "aluno"


def _usuario_livre(conn, base: str) -> str:
    candidato, n = base, 1
    while conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (candidato,)).fetchone():
        n += 1
        candidato = f"{base}{n}"
    return candidato


# ——— Consultas ———

def _papel_de(row) -> str:
    try:
        papel = str(row["papel"] or PAPEL_ALUNO).strip().lower()
    except (KeyError, IndexError, TypeError):
        papel = PAPEL_ALUNO
    return papel if papel in PAPEIS else PAPEL_ALUNO


def _como_dict(row) -> dict[str, Any]:
    return {
        "id": int(row["id"]),
        "usuario": row["usuario"],
        "nome_completo": row["nome_completo"],
        "telefone": row["telefone"],
        "papel": _papel_de(row),
        "ativo": int(row["ativo"]) if "ativo" in row.keys() else 1,
        "cargo_alvo": row["cargo_alvo"] if "cargo_alvo" in row.keys() else None,
    }


def eh_master(usuario: dict[str, Any] | None) -> bool:
    return bool(usuario) and str(usuario.get("papel") or "") == PAPEL_MASTER


def exigir_master(usuario: dict[str, Any] | None) -> dict[str, Any]:
    """Garante papel master no servidor. Levanta PermissionError se não for."""
    if not eh_master(usuario):
        raise PermissionError("Ação restrita ao administrador (master).")
    return usuario  # type: ignore[return-value]


def perfil_completo(usuario_id: int, db_path: Path | None = None) -> dict[str, Any] | None:
    """Dados de perfil, incluindo se já existe pergunta de segurança."""
    with connect(db_path) as conn:
        row = conn.execute(
            """
            SELECT id, usuario, nome_completo, telefone, criado_em, ultimo_acesso,
                   pergunta_seguranca, papel, ativo, cargo_alvo
            FROM usuarios WHERE id = ? AND ativo = 1
            """,
            (int(usuario_id),),
        ).fetchone()
    if not row:
        return None
    dados = dict(row)
    dados["papel"] = _papel_de(row)
    dados["tem_pergunta"] = bool(dados.pop("pergunta_seguranca", None))
    return dados


def alterar_senha(
    usuario_id: int,
    senha_atual: str,
    senha_nova: str,
    db_path: Path | None = None,
) -> None:
    """Troca a senha exigindo a senha atual. Levanta ValueError em caso de erro."""
    validar_senha(senha_nova)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT senha_hash FROM usuarios WHERE id = ? AND ativo = 1", (int(usuario_id),)
        ).fetchone()
        if not row:
            raise ValueError("Usuário não encontrado.")
        if not verificar_senha(senha_atual or "", row["senha_hash"]):
            raise ValueError("Senha atual incorreta.")
        if verificar_senha(senha_nova, row["senha_hash"]):
            raise ValueError("A nova senha precisa ser diferente da atual.")
        conn.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
            (hash_senha(senha_nova), int(usuario_id)),
        )
        conn.commit()


def definir_pergunta_seguranca(
    usuario_id: int,
    senha_atual: str,
    pergunta: str,
    resposta: str,
    db_path: Path | None = None,
) -> None:
    """Cadastra/atualiza a pergunta de segurança (exige a senha atual)."""
    if pergunta not in PERGUNTAS_SEGURANCA:
        raise ValueError("Escolha uma pergunta da lista.")
    validar_resposta(resposta)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT senha_hash FROM usuarios WHERE id = ? AND ativo = 1", (int(usuario_id),)
        ).fetchone()
        if not row:
            raise ValueError("Usuário não encontrado.")
        if not verificar_senha(senha_atual or "", row["senha_hash"]):
            raise ValueError("Senha atual incorreta.")
        conn.execute(
            "UPDATE usuarios SET pergunta_seguranca = ?, resposta_hash = ? WHERE id = ?",
            (pergunta, hash_senha(normalizar_resposta(resposta)), int(usuario_id)),
        )
        conn.commit()


def pergunta_do_login(login: str, db_path: Path | None = None) -> str | None:
    """Pergunta de segurança do usuário, ou None se não houver login/pergunta."""
    with connect(db_path) as conn:
        row = _buscar_por_login(conn, login)
    if not row:
        return None
    return row["pergunta_seguranca"] if "pergunta_seguranca" in row.keys() else None


def redefinir_com_resposta(
    login: str,
    resposta: str,
    senha_nova: str,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Redefine a senha usando a resposta de segurança. Levanta ValueError."""
    validar_senha(senha_nova)
    with connect(db_path) as conn:
        row = _buscar_por_login(conn, login)
        if not row:
            raise ValueError("Usuário não encontrado.")
        chave = set(row.keys())
        if "resposta_hash" not in chave or not row["resposta_hash"]:
            raise ValueError(
                "Esta conta ainda não tem pergunta de segurança. "
                "Entre e cadastre uma em Meu perfil."
            )
        if not verificar_senha(normalizar_resposta(resposta), row["resposta_hash"]):
            raise ValueError("Resposta de segurança incorreta.")
        if verificar_senha(senha_nova, row["senha_hash"]):
            raise ValueError("A nova senha precisa ser diferente da atual.")
        conn.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
            (hash_senha(senha_nova), row["id"]),
        )
        conn.commit()
        return _como_dict(row)


def _digitos_login(login: str) -> str | None:
    """Dígitos nacionais para busca. Não levanta erro: telefone inválido não casa."""
    digitos = re.sub(r"\D", "", login or "")
    if len(digitos) in (12, 13) and digitos.startswith("55"):
        digitos = digitos[2:]
    if len(digitos) in (10, 11):
        return digitos
    return None


def _buscar_por_login(conn, login: str):
    ident = (login or "").strip()
    if not ident:
        return None
    row = conn.execute(
        "SELECT * FROM usuarios WHERE usuario = ? AND ativo = 1",
        (ident,),
    ).fetchone()
    if row:
        return row
    digitos = _digitos_login(ident)
    if digitos:
        row = conn.execute(
            "SELECT * FROM usuarios WHERE telefone = ? AND ativo = 1",
            (digitos,),
        ).fetchone()
        if row:
            return row
    return conn.execute(
        "SELECT * FROM usuarios WHERE lower(nome_completo) = lower(?) AND ativo = 1",
        (ident,),
    ).fetchone()


def autenticar(login: str, senha: str, db_path: Path | None = None) -> dict[str, Any] | None:
    """Retorna o usuário autenticado ou None."""
    with connect(db_path) as conn:
        row = _buscar_por_login(conn, login)
        if not row or not verificar_senha(senha or "", row["senha_hash"]):
            return None
        agora = datetime.now(timezone.utc).isoformat()
        conn.execute("UPDATE usuarios SET ultimo_acesso = ? WHERE id = ?", (agora, row["id"]))
        conn.commit()
        return _como_dict(row)


def criar_usuario(
    nome_completo: str,
    telefone: str,
    senha: str,
    db_path: Path | None = None,
    *,
    pergunta: str | None = None,
    resposta: str | None = None,
    papel: str = PAPEL_ALUNO,
    usuario_login: str | None = None,
    ator: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Cadastra um usuário novo. Levanta ValueError com mensagem amigável.

    Cadastro público foi removido: passe ator=master (ou use garantir_master).
    pergunta e resposta são opcionais. Se um dos dois vier, os dois são validados.
    """
    exigir_master(ator)
    papel_limpo = (papel or PAPEL_ALUNO).strip().lower()
    if papel_limpo not in PAPEIS:
        raise ValueError("Papel inválido.")
    nome = validar_nome(nome_completo)
    tel = normalizar_telefone(telefone)
    validar_senha(senha)
    pergunta_valor = None
    resposta_hash = None
    if pergunta is not None or resposta is not None:
        if pergunta not in PERGUNTAS_SEGURANCA:
            raise ValueError("Escolha uma pergunta da lista.")
        validar_resposta(resposta or "")
        pergunta_valor = pergunta
        resposta_hash = hash_senha(normalizar_resposta(resposta or ""))

    with connect(db_path) as conn:
        if conn.execute("SELECT 1 FROM usuarios WHERE telefone = ?", (tel,)).fetchone():
            raise ValueError("Este telefone já está cadastrado.")
        if usuario_login:
            base = re.sub(r"[^a-z0-9._-]+", ".", usuario_login.strip().lower()).strip(".")
            if not base:
                raise ValueError("Informe um usuário válido.")
            if conn.execute("SELECT 1 FROM usuarios WHERE usuario = ?", (base,)).fetchone():
                raise ValueError("Este usuário já existe.")
            usuario = base
        else:
            usuario = _usuario_livre(conn, _slug_usuario(nome))
        agora = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT INTO usuarios (
                usuario, nome_completo, telefone, senha_hash, criado_em, ultimo_acesso,
                pergunta_seguranca, resposta_hash, papel, ativo
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                usuario,
                nome,
                tel,
                hash_senha(senha),
                agora,
                agora,
                pergunta_valor,
                resposta_hash,
                papel_limpo,
            ),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM usuarios WHERE usuario = ?", (usuario,)
        ).fetchone()
        return _como_dict(row)


def contar_usuarios(db_path: Path | None = None) -> int:
    with connect(db_path) as conn:
        return int(conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"])


def listar_usuarios(
    db_path: Path | None = None,
    *,
    ator: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    exigir_master(ator)
    with connect(db_path) as conn:
        rows = conn.execute(
            """
            SELECT id, usuario, nome_completo, telefone, criado_em, ultimo_acesso,
                   ativo, papel
            FROM usuarios ORDER BY nome_completo
            """
        ).fetchall()
    return [_como_dict(r) | {
        "criado_em": r["criado_em"],
        "ultimo_acesso": r["ultimo_acesso"],
    } for r in rows]


def atualizar_usuario(
    usuario_id: int,
    *,
    nome_completo: str | None = None,
    telefone: str | None = None,
    papel: str | None = None,
    ativo: bool | None = None,
    cargo_alvo: str | None = None,
    ator: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    exigir_master(ator)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM usuarios WHERE id = ?", (int(usuario_id),)
        ).fetchone()
        if not row:
            raise ValueError("Usuário não encontrado.")
        nome = validar_nome(nome_completo) if nome_completo is not None else row["nome_completo"]
        tel = normalizar_telefone(telefone) if telefone is not None else row["telefone"]
        if telefone is not None:
            outro = conn.execute(
                "SELECT id FROM usuarios WHERE telefone = ? AND id <> ?",
                (tel, int(usuario_id)),
            ).fetchone()
            if outro:
                raise ValueError("Este telefone já está cadastrado.")
        papel_novo = _papel_de(row) if papel is None else str(papel).strip().lower()
        if papel_novo not in PAPEIS:
            raise ValueError("Papel inválido.")
        ativo_novo = int(row["ativo"]) if ativo is None else (1 if ativo else 0)
        cargo_novo = row["cargo_alvo"] if cargo_alvo is None else cargo_alvo
        conn.execute(
            """
            UPDATE usuarios
            SET nome_completo = ?, telefone = ?, papel = ?, ativo = ?, cargo_alvo = ?
            WHERE id = ?
            """,
            (nome, tel, papel_novo, ativo_novo, cargo_novo, int(usuario_id)),
        )
        conn.commit()
        novo = conn.execute(
            "SELECT * FROM usuarios WHERE id = ?", (int(usuario_id),)
        ).fetchone()
        return _como_dict(novo)


def atualizar_cargo_alvo(
    usuario_id: int,
    cargo_alvo: str | None,
    *,
    ator: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> dict[str, Any]:
    """Atualiza o cargo-alvo do próprio usuário (ou master atualiza qualquer um)."""
    with connect(db_path) as conn:
        # Verifica permissão ANTES de buscar o usuário: só o próprio usuário ou master pode alterar
        if ator is not None and not eh_master(ator):
            if int(ator.get("id", 0)) != int(usuario_id):
                raise PermissionError("Só pode alterar o próprio cargo-alvo.")

        row = conn.execute(
            "SELECT * FROM usuarios WHERE id = ? AND ativo = 1", (int(usuario_id),)
        ).fetchone()
        if not row:
            raise ValueError("Usuário não encontrado.")
        conn.execute(
            "UPDATE usuarios SET cargo_alvo = ? WHERE id = ?",
            (cargo_alvo, int(usuario_id)),
        )
        conn.commit()
        novo = conn.execute(
            "SELECT * FROM usuarios WHERE id = ?", (int(usuario_id),)
        ).fetchone()
        return _como_dict(novo)


def redefinir_senha_admin(
    usuario_id: int,
    senha_nova: str,
    *,
    ator: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> None:
    exigir_master(ator)
    validar_senha(senha_nova)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT id FROM usuarios WHERE id = ?", (int(usuario_id),)
        ).fetchone()
        if not row:
            raise ValueError("Usuário não encontrado.")
        conn.execute(
            "UPDATE usuarios SET senha_hash = ? WHERE id = ?",
            (hash_senha(senha_nova), int(usuario_id)),
        )
        conn.commit()


def desativar_usuario(
    usuario_id: int,
    *,
    ator: dict[str, Any] | None = None,
    db_path: Path | None = None,
) -> None:
    atualizar_usuario(usuario_id, ativo=False, ator=ator, db_path=db_path)


def garantir_master(db_path: Path | None = None) -> dict[str, Any] | None:
    """Cria ou atualiza o master a partir de MASTER_USER / MASTER_PASSWORD.

    Se o usuário já existir, atualiza a senha (hash) se a do secret for diferente,
    e garante papel=master e ativo=1.
    """
    login = (valor("MASTER_USER") or "").strip()
    senha = valor("MASTER_PASSWORD") or ""
    if not login or not senha:
        return None
    senha_hash_novo = hash_senha(senha)
    with connect(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM usuarios WHERE lower(usuario) = lower(?)",
            (login,),
        ).fetchone()
        if row:
            atualizar = False
            # Verifica se precisa atualizar papel/ativo
            if _papel_de(row) != PAPEL_MASTER or int(row["ativo"] or 0) != 1:
                atualizar = True
            # Verifica se a senha mudou
            if not verificar_senha(senha, row["senha_hash"]):
                atualizar = True
            if atualizar:
                conn.execute(
                    "UPDATE usuarios SET papel = ?, ativo = 1, senha_hash = ? WHERE id = ?",
                    (PAPEL_MASTER, senha_hash_novo, int(row["id"])),
                )
                conn.commit()
                row = conn.execute(
                    "SELECT * FROM usuarios WHERE id = ?", (int(row["id"]),)
                ).fetchone()
            return _como_dict(row)
        agora = datetime.now(timezone.utc).isoformat()
        nome = login if " " in login else f"Admin {login}"
        # telefone sintético único para o master (não usado no login)
        tel = f"0000000{int(datetime.now(timezone.utc).timestamp()) % 10000:04d}"
        while conn.execute("SELECT 1 FROM usuarios WHERE telefone = ?", (tel,)).fetchone():
            tel = f"0000000{secrets.randbelow(10000):04d}"
        conn.execute(
            """
            INSERT INTO usuarios (
                usuario, nome_completo, telefone, senha_hash, criado_em, ultimo_acesso,
                papel, ativo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (login, nome, tel, senha_hash_novo, agora, agora, PAPEL_MASTER),
        )
        conn.commit()
        row = conn.execute(
            "SELECT * FROM usuarios WHERE lower(usuario) = lower(?)",
            (login,),
        ).fetchone()
        return _como_dict(row) if row else None


def garantir_usuarios_iniciais(db_path: Path | None = None) -> int:
    """Cria os 10 usuários de demonstração se a tabela estiver vazia.

    Só roda com SEED_DEMO_USERS=1 no ambiente ou em st.secrets (padrão: off).
    O cadastro normal (criar_usuario) não depende disso.
    """
    if not ligado("SEED_DEMO_USERS", padrao=False):
        return 0
    with connect(db_path) as conn:
        existentes = int(conn.execute("SELECT COUNT(*) AS c FROM usuarios").fetchone()["c"])
        if existentes:
            _backfill_pergunta_demo(conn)
            return 0
        agora = datetime.now(timezone.utc).isoformat()
        senha_hash = hash_senha(SENHA_PADRAO_DEMO)
        resposta_hash = hash_senha(normalizar_resposta(RESPOSTA_PADRAO_DEMO))
        from modules.db import insert_ignore_sql

        sql = insert_ignore_sql(
            "usuarios",
            "usuario, nome_completo, telefone, senha_hash, criado_em, "
            "pergunta_seguranca, resposta_hash, papel",
            "?, ?, ?, ?, ?, ?, ?, ?",
            "usuario",
        )
        conn.executemany(
            sql,
            [
                (
                    u,
                    n,
                    t,
                    senha_hash,
                    agora,
                    PERGUNTAS_SEGURANCA[0],
                    resposta_hash,
                    PAPEL_ALUNO,
                )
                for u, n, t in USUARIOS_INICIAIS
            ],
        )
        conn.commit()
        return len(USUARIOS_INICIAIS)


def _backfill_pergunta_demo(conn) -> int:
    """Dá pergunta de segurança às contas demo que ainda usam a senha padrão.

    Contas demo já personalizadas (senha trocada) ficam intocadas de propósito:
    sobrescrever a recuperação de uma conta em uso seria pior que não ter.
    """
    nomes = {u for u, _, _ in USUARIOS_INICIAIS}
    linhas = conn.execute(
        """
        SELECT id, senha_hash FROM usuarios
        WHERE usuario IN ({}) AND (resposta_hash IS NULL OR resposta_hash = '')
        """.format(",".join("?" * len(nomes))),
        tuple(nomes),
    ).fetchall()
    if not linhas:
        return 0
    resposta_hash = hash_senha(normalizar_resposta(RESPOSTA_PADRAO_DEMO))
    alterados = 0
    for row in linhas:
        if not verificar_senha(SENHA_PADRAO_DEMO, row["senha_hash"]):
            continue
        conn.execute(
            """
            UPDATE usuarios SET pergunta_seguranca = ?, resposta_hash = ? WHERE id = ?
            """,
            (PERGUNTAS_SEGURANCA[0], resposta_hash, row["id"]),
        )
        alterados += 1
    if alterados:
        conn.commit()
    return alterados

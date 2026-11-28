from __future__ import annotations

import json
import re
from pathlib import Path

from modules.db import DB_PATH, DATA, connect, init_db, insert_ignore_sql, invalidate_count_questoes_cache

JSON_PADRAO = DATA / "banco_real" / "BANCO_REAL_TRT4.json"

TOPICOS_PADRAO = [
    ("Língua Portuguesa", None, 1.2),
    ("Matemática e Raciocínio Lógico", None, 1.1),
    ("Noções de Legislação", None, 1.0),
    ("Noções de Direitos Humanos", None, 0.9),
    ("Noções de Informática", None, 1.0),
    ("Direito do Trabalho", None, 2.0),
    ("Direito Processual do Trabalho", None, 2.0),
    ("Direito Administrativo", None, 1.8),
    ("Direito Constitucional", None, 1.8),
]


def _tem_html(item: dict) -> int:
    """Detecta se as alternativas contêm HTML (para o campo alt_html)."""
    if item.get("alt_formato") == "html":
        return 1
    return any(
        "<" in str(item.get(k, "")) for k in ("alt_a", "alt_b", "alt_c", "alt_d", "alt_e")
    )


def _upsert_topicos(conn) -> None:
    sql = insert_ignore_sql(
        "topicos", "nome, pai, peso_edital", "?, ?, ?", "nome"
    )
    for nome, pai, peso in TOPICOS_PADRAO:
        conn.execute(sql, (nome, pai, peso))
    for row in conn.execute("SELECT DISTINCT disciplina, topico FROM questoes WHERE ativo = 1"):
        conn.execute(sql, (row["topico"], row["disciplina"], 1.0))


def importar_json(
    json_path: Path,
    db_path: Path | None = None,
    *,
    limpar: bool = False,
    limpar_questoes: bool | None = None,
    limpar_historico: bool = False,
    arquivar: bool = False,
) -> int:
    """Importa questões do JSON.

    Nunca apaga a tabela usuarios. Histórico só é limpo se limpar_historico=True
    (ou limpar=True, compatível com o comportamento antigo do admin).
    arquivar=True: apenas marca as antigas ativo=0 antes de inserir as novas (ativo=1).
    Deduplica por (hash do enunciado, cargo): não insere questões que já existem no banco.
    Idempotente: questões já existentes (ativas ou inativas) são atualizadas/reactivadas, não duplicadas.
    """
    import hashlib

    path = db_path or DB_PATH
    init_db(path)
    apagar_q = limpar if limpar_questoes is None else limpar_questoes
    apagar_h = limpar or limpar_historico
    itens = json.loads(json_path.read_text(encoding="utf-8"))
    with connect(path) as conn:
        if apagar_q:
            n_hist = int(
                conn.execute("SELECT COUNT(*) AS c FROM historico").fetchone()["c"]
            )
            if n_hist and not apagar_h:
                raise ValueError(
                    "Há histórico gravado. Para substituir as questões, marque "
                    "também a limpeza do histórico (usuários não são apagados)."
                )
            if apagar_h or n_hist:
                conn.execute("DELETE FROM historico")
            conn.execute("DELETE FROM questoes")
        elif apagar_h:
            conn.execute("DELETE FROM historico")
        elif arquivar:
            # Arquiva questões antigas (marca ativo=0) antes de inserir novas
            conn.execute("UPDATE questoes SET ativo = 0")

        # Buscar enunciados já existentes para deduplicação (ativo OU inativo)
        # Chave: (hash do enunciado, cargo) - uma por cargo
        existentes = set()
        for row in conn.execute("SELECT enunciado, cargo FROM questoes"):
            enunciado = (row["enunciado"] or "").strip()
            cargo = row["cargo"] or ""
            h = hashlib.md5((enunciado + "|" + cargo).encode("utf-8")).hexdigest()
            existentes.add(h)

        sql = """
            INSERT INTO questoes (
                enunciado, alt_a, alt_b, alt_c, alt_d, alt_e, gabarito,
                disciplina, topico, subtopico, dificuldade, ano, banca,
                tempo_medio_esperado, peso, prova_ref, cargo,
                orgao, numero_questao, caderno_tipo, codigo_caderno, prova_id, bloco,
                grupo_id, desatualizada, desatualizada_motivo, gabarito_fonte, alt_html, ativo
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            ON CONFLICT(enunciado, cargo) DO UPDATE SET
                alt_a=excluded.alt_a, alt_b=excluded.alt_b, alt_c=excluded.alt_c,
                alt_d=excluded.alt_d, alt_e=excluded.alt_e, gabarito=excluded.gabarito,
                disciplina=excluded.disciplina, topico=excluded.topico,
                subtopico=excluded.subtopico, dificuldade=excluded.dificuldade,
                ano=excluded.ano, banca=excluded.banca,
                tempo_medio_esperado=excluded.tempo_medio_esperado,
                peso=excluded.peso, prova_ref=excluded.prova_ref,
                cargo=excluded.cargo, orgao=excluded.orgao,
                numero_questao=excluded.numero_questao,
                caderno_tipo=excluded.caderno_tipo, codigo_caderno=excluded.codigo_caderno,
                prova_id=excluded.prova_id, bloco=excluded.bloco,
                grupo_id=excluded.grupo_id, desatualizada=excluded.desatualizada,
                desatualizada_motivo=excluded.desatualizada_motivo,
                gabarito_fonte=excluded.gabarito_fonte, alt_html=excluded.alt_html,
                ativo=1
        """
        # Adicionar constraint unique se não existir
        try:
            conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_questoes_enunciado_cargo ON questoes(enunciado, cargo)")
        except Exception:
            pass

        novos = 0
        for item in itens:
            enunciado = (item["enunciado"] or "").strip()
            cargo = item.get("cargo", "Técnico Judiciário - Área Administrativa") or ""
            h = hashlib.md5((enunciado + "|" + cargo).encode("utf-8")).hexdigest()
            if h in existentes:
                continue  # já existe (mesmo enunciado + cargo), pula
            conn.execute(
                sql,
                (
                    enunciado,
                    item.get("alt_a", ""),
                    item.get("alt_b", ""),
                    item.get("alt_c", ""),
                    item.get("alt_d", ""),
                    item.get("alt_e", ""),
                    item.get("gabarito", "").upper(),
                    item.get("disciplina", ""),
                    item.get("topico", ""),
                    item.get("subtopico") or item.get("topico", ""),
                    int(item.get("dificuldade", 2)),
                    int(item.get("ano", 0)) or None,
                    item.get("banca", ""),
                    int(item.get("tempo_medio_esperado", 90)),
                    int(item.get("peso", 1)),
                    item.get("prova_ref"),
                    cargo,
                    item.get("orgao"),
                    item.get("numero_questao"),
                    item.get("caderno_tipo"),
                    item.get("codigo_caderno"),
                    item.get("prova_id"),
                    item.get("bloco"),
                    item.get("grupo_id"),
                    1 if item.get("desatualizada") else 0,
                    item.get("desatualizada_motivo"),
                    item.get("gabarito_fonte"),
                    _tem_html(item),
                ),
            )
            existentes.add(h)
            novos += 1
        _upsert_topicos(conn)
        conn.commit()
        invalidate_count_questoes_cache()
        return int(conn.execute("SELECT COUNT(*) AS c FROM questoes WHERE ativo = 1").fetchone()["c"])


def importar_padrao(
    db_path: Path | None = None,
    regenerar_json: bool = False,
    *,
    limpar_questoes: bool = False,
    limpar_historico: bool = False,
    arquivar: bool = False,
) -> int:
    """Carga o banco real (BANCO_REAL_TRT4.json). No bootstrap use limpar_*=False para não apagar dados.

    Se o banco tiver 0 questões, importa o banco real automaticamente (arquivando as antigas se houver).
    arquivar=True: apenas marca as antigas ativo=0 antes de inserir as novas (ativo=1).

    Se o JSON real não existir, falha claramente sem gerar questões sintéticas.
    """
    if not JSON_PADRAO.exists():
        raise FileNotFoundError(
            f"Banco real não encontrado em {JSON_PADRAO}. "
            "Coloque o arquivo BANCO_REAL_TRT4.json em data/banco_real/ e faça novo deploy."
        )
    if regenerar_json:
        raise ValueError(
            "regenerar_json=True não é mais suportado. "
            "Use o arquivo BANCO_REAL_TRT4.json como fonte única."
        )
    return importar_json(
        JSON_PADRAO,
        db_path=db_path,
        limpar_questoes=limpar_questoes,
        limpar_historico=limpar_historico,
        arquivar=arquivar,
    )


if __name__ == "__main__":
    n = importar_padrao(limpar_questoes=True, limpar_historico=True)
    print(f"Banco pronto com {n} questões em {DB_PATH}")

"""Testes do simulado pelo edital (distribuição proporcional, só questões do edital)."""
import sqlite3
from pathlib import Path

import pytest

from modules.edital import carregar_edital, disciplina_do_edital, distribuir, montar_simulado_edital

CARGO = "Técnico Judiciário - Área Administrativa"

EDITAL = {
    "edital": "Teste",
    "cargo": CARGO,
    "excluir_desatualizadas": True,
    "disciplinas": [
        {"nome": "Português", "bloco": "G", "peso": 1, "questoes": 2,
         "banco": [{"disciplina": "Língua Portuguesa"}]},
        {"nome": "Direitos Humanos", "bloco": "G", "peso": 1, "questoes": 2,
         "banco": [{"disciplina": "Noções de Direitos Humanos"}]},
        {"nome": "Legislação", "bloco": "G", "peso": 1, "questoes": 2,
         "banco": [{"disciplina": "Noções de Legislação", "topicos": ["Organização judiciária"]}]},
        {"nome": "Dir. Adm", "bloco": "E", "peso": 2, "questoes": 6,
         "banco": [{"disciplina": "Direito Administrativo"},
                   {"disciplina": "Noções de Legislação", "topicos": ["Servidores públicos"]}]},
    ],
}


@pytest.fixture
def conn():
    c = sqlite3.connect(":memory:")
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE questoes (id INTEGER PRIMARY KEY, disciplina TEXT, topico TEXT, cargo TEXT,
                 ativo INTEGER, desatualizada INTEGER, grupo_id TEXT)""")
    rows = []
    i = 0

    def add(n, disc, top, cargo=CARGO, ativo=1, desat=0):
        nonlocal i
        for _ in range(n):
            i += 1
            rows.append((i, disc, top, cargo, ativo, desat, None))

    add(10, "Língua Portuguesa", "Crase")
    add(1, "Noções de Legislação", "Organização judiciária")
    add(5, "Noções de Legislação", "Organização judiciária", cargo="Analista Judiciário - Área Judiciária")
    add(5, "Noções de Legislação", "Transparência")  # fora do edital
    add(4, "Direito Administrativo", "Atos")
    add(4, "Noções de Legislação", "Servidores públicos")
    add(5, "Direito Administrativo", "Atos", ativo=0)  # arquivada
    add(5, "Direito Administrativo", "Atos", desat=1)  # desatualizada
    c.executemany("INSERT INTO questoes VALUES (?,?,?,?,?,?,?)", rows)
    yield c
    c.close()


def test_distribuir_proporcional_soma_total():
    assert distribuir(EDITAL, 12) == {"Português": 2, "Direitos Humanos": 2, "Legislação": 2, "Dir. Adm": 6}
    plano = distribuir(EDITAL, 6)
    assert sum(plano.values()) == 6 and plano["Dir. Adm"] == 3
    for n in (1, 7, 25, 60):
        assert sum(distribuir(EDITAL, n).values()) == n


def test_edital_real_60_questoes_30_30():
    ed = carregar_edital()
    assert ed["cargo"] == CARGO and ed["banca"] == "FCC"
    plano = distribuir(ed, 60)
    blocos = {}
    for d in ed["disciplinas"]:
        blocos[d["bloco"]] = blocos.get(d["bloco"], 0) + plano[d["nome"]]
    assert blocos == {"Conhecimentos Gerais": 30, "Conhecimentos Específicos": 30}


def test_fora_do_edital():
    assert disciplina_do_edital(EDITAL, "Noções de Legislação", "Transparência") is None
    assert disciplina_do_edital(EDITAL, "Noções de Legislação", "Servidores públicos") == "Dir. Adm"
    assert disciplina_do_edital(EDITAL, "Contabilidade", "X") is None


def test_monta_so_questoes_do_edital_ativas_e_completa(conn):
    linhas, info = montar_simulado_edital(conn, 12, EDITAL)
    assert len(linhas) == 12
    assert len({r["id"] for r in linhas}) == 12
    for r in linhas:
        assert r["ativo"] == 1 and r["desatualizada"] == 0
        assert disciplina_do_edital(EDITAL, r["disciplina"], r["topico"]) is not None
    plano = {p["disciplina"]: p for p in info["plano"]}
    # Legislação: 1 do cargo + 1 de outro cargo, com aviso
    assert plano["Legislação"]["do_cargo"] == 1 and plano["Legislação"]["outros_cargos"] == 1
    assert any("Legislação" in a and "outros cargos" in a for a in info["avisos"])
    # Direitos Humanos não tem questão: vagas vão para o mesmo bloco e há aviso
    assert plano["Direitos Humanos"]["faltou"] == 2 and plano["Direitos Humanos"]["redistribuidas"] == 2
    assert any("Direitos Humanos" in a for a in info["avisos"])
    pesos = [info["peso_por_id"][r["id"]] for r in linhas]
    assert pesos.count(2) == 6 and pesos.count(1) == 6


def test_criar_sessao_modo_edital(init_test_db: Path):
    from modules.simulador import criar_sessao

    s = criar_sessao("edital", quantidade=60, db_path=init_test_db)
    assert s.modo == "edital"
    assert "edital" in s.metadados
    assert len(s.questoes) <= 60

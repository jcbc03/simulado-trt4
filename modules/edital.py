"""Simulado pelo edital: distribui as questões reais conforme o edital do TRT4 (data/edital_trt4.json)."""
from __future__ import annotations

import json
import random
from functools import lru_cache
from pathlib import Path
from typing import Any

EDITAL_PATH = Path(__file__).resolve().parent.parent / "data" / "edital_trt4.json"


@lru_cache(maxsize=4)
def carregar_edital(path: str | None = None) -> dict[str, Any]:
    with open(path or EDITAL_PATH, encoding="utf-8") as f:
        return json.load(f)


def cargo_edital(edital: dict | None = None) -> str:
    return (edital or carregar_edital())["cargo"]


def distribuir(edital: dict, total: int) -> dict[str, int]:
    """Quantas questões de cada disciplina do edital num simulado de `total` questões (maiores restos)."""
    discs = edital["disciplinas"]
    soma = sum(int(d["questoes"]) for d in discs) or 1
    total = max(0, int(total))
    exatos = [(d["nome"], total * int(d["questoes"]) / soma) for d in discs]
    plano = {nome: int(v) for nome, v in exatos}
    sobra = total - sum(plano.values())
    for nome, v in sorted(exatos, key=lambda x: x[1] - int(x[1]), reverse=True)[:sobra]:
        plano[nome] += 1
    return plano


def disciplina_do_edital(edital: dict, disciplina: str, topico: str | None) -> str | None:
    """Nome da disciplina do edital que cobre a questão, ou None se ela estiver fora do edital."""
    for d in edital["disciplinas"]:
        for m in d["banco"]:
            if m["disciplina"] != disciplina:
                continue
            if "topicos" in m and topico not in m["topicos"]:
                continue
            if topico in m.get("excluir_topicos", []):
                continue
            return d["nome"]
    return None


def _where_mapa(mapa: list[dict]) -> tuple[str, tuple]:
    partes, params = [], []
    for m in mapa:
        cond, p = ["disciplina = ?"], [m["disciplina"]]
        if m.get("topicos"):
            cond.append(f"topico IN ({','.join('?' * len(m['topicos']))})")
            p += m["topicos"]
        if m.get("excluir_topicos"):
            cond.append(f"COALESCE(topico, '') NOT IN ({','.join('?' * len(m['excluir_topicos']))})")
            p += m["excluir_topicos"]
        partes.append("(" + " AND ".join(cond) + ")")
        params += p
    return "(" + " OR ".join(partes or ["1=0"]) + ")", tuple(params)


def _buscar(conn, edital: dict, disc: dict, cargo: str, mesmo_cargo: bool) -> list:
    where, params = _where_mapa(disc["banco"])
    filtro = "ativo = 1 AND " + where
    if edital.get("excluir_desatualizadas", True):
        filtro += " AND COALESCE(desatualizada, 0) = 0"
    filtro += " AND cargo = ?" if mesmo_cargo else " AND COALESCE(cargo, '') <> ?"
    return list(conn.execute(f"SELECT * FROM questoes WHERE {filtro}", params + (cargo,)).fetchall())


def _sortear(rows: list, n: int, ids: set, grupos: set) -> list:
    rows = list(rows)
    random.shuffle(rows)
    out = []
    for r in rows:
        if len(out) >= n:
            break
        g = r["grupo_id"]
        if r["id"] in ids or (g and g in grupos):
            continue
        out.append(r)
        ids.add(r["id"])
        if g:
            grupos.add(g)
    return out


def montar_simulado_edital(conn, total: int = 60, edital: dict | None = None) -> tuple[list, dict]:
    """Retorna (linhas, info). info = {'plano': [...], 'avisos': [...], 'peso_por_id': {...}}."""
    edital = edital or carregar_edital()
    cargo = edital["cargo"]
    plano = distribuir(edital, total)
    ids: set = set()
    grupos: set = set()
    escolhidas: dict[str, list] = {}
    linhas_plano, avisos = [], []

    for d in edital["disciplinas"]:
        alvo = plano[d["nome"]]
        do_cargo = _buscar(conn, edital, d, cargo, True)
        sel = _sortear(do_cargo, alvo, ids, grupos)
        n_cargo = len(sel)
        if len(sel) < alvo:
            outros = _buscar(conn, edital, d, cargo, False)
            sel += _sortear(outros, alvo - len(sel), ids, grupos)
        n_outros = len(sel) - n_cargo
        escolhidas[d["nome"]] = sel
        if n_outros:
            avisos.append(
                f"{d['nome']}: só {n_cargo} questão(ões) de {cargo}; completei com {n_outros} "
                "da mesma disciplina de outros cargos (provas reais TRT4/FCC)."
            )
        linhas_plano.append({"disciplina": d["nome"], "bloco": d["bloco"], "edital": alvo,
                             "do_cargo": n_cargo, "outros_cargos": n_outros, "faltou": alvo - len(sel)})

    # Disciplina sem questão real suficiente: redistribui no mesmo bloco (depois em qualquer bloco).
    faltando = sum(p["faltou"] for p in linhas_plano)
    for p in linhas_plano:
        if p["faltou"]:
            avisos.append(f"{p['disciplina']}: não há questões reais suficientes no banco "
                          f"(faltaram {p['faltou']}); vagas redistribuídas entre as outras disciplinas.")
    if faltando:
        pools: dict[tuple, list] = {}

        def pool(d: dict, mesmo_cargo: bool) -> list:
            chave = (d["nome"], mesmo_cargo)
            if chave not in pools:
                pools[chave] = _buscar(conn, edital, d, cargo, mesmo_cargo)
            return pools[chave]

        for p in linhas_plano:
            if not p["faltou"]:
                continue
            resta = p["faltou"]
            outras = [d for d in edital["disciplinas"] if d["nome"] != p["disciplina"]]
            mesmo_bloco = [d for d in outras if d["bloco"] == p["bloco"]]
            outro_bloco = [d for d in outras if d["bloco"] != p["bloco"]]
            for grupo in (mesmo_bloco, outro_bloco):
                while resta:
                    antes = resta
                    for d in grupo:
                        if not resta:
                            break
                        # prioriza questões do próprio cargo
                        novo = (_sortear(pool(d, True), 1, ids, grupos)
                                or _sortear(pool(d, False), 1, ids, grupos))
                        if novo:
                            escolhidas[d["nome"]] += novo
                            resta -= 1
                    if resta == antes:
                        break
            p["redistribuidas"] = p["faltou"] - resta

    peso_por_id = {}
    linhas = []
    for d in edital["disciplinas"]:
        for r in escolhidas[d["nome"]]:
            peso_por_id[r["id"]] = int(d["peso"])
            linhas.append(r)
    random.shuffle(linhas)
    return linhas, {"plano": linhas_plano, "avisos": avisos, "peso_por_id": peso_por_id,
                    "edital": edital["edital"], "nota": edital.get("nota_distribuicao", "")}


def disponibilidade(conn, edital: dict | None = None) -> list[dict]:
    """Quantas questões reais/ativas existem por disciplina do edital (do cargo e de outros cargos)."""
    edital = edital or carregar_edital()
    out = []
    for d in edital["disciplinas"]:
        cargo_rows = _buscar(conn, edital, d, edital["cargo"], True)
        outros = _buscar(conn, edital, d, edital["cargo"], False)
        gr = {r["grupo_id"] or f"id{r['id']}" for r in cargo_rows}
        outros_unicos = {r["grupo_id"] or f"id{r['id']}" for r in outros} - gr
        out.append({"disciplina": d["nome"], "edital_60q": d["questoes"],
                    "do_cargo": len(gr), "outros_cargos": len(outros_unicos)})
    return out

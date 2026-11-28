"""Fallback de modelos: 404/503/429/504 nos dois primeiros → terceiro responde."""
from __future__ import annotations

import unittest
from unittest.mock import patch

from modules import ia_gemini as ia


class _ErroApi(Exception):
    def __init__(self, code: int, status: str = "") -> None:
        self.code = code
        self.status = status
        super().__init__(f"codigo={code} status={status}")


class TestReservaModelos(unittest.TestCase):
    def setUp(self) -> None:
        ia._modelo_ruim_ate.clear()
        ia._falha_ate.clear()
        ia._modelo_em_uso = None

    def test_terceiro_modelo_apos_falhas_transitorias_e_404(self) -> None:
        casos = (
            (404, "NOT_FOUND"),
            (503, "UNAVAILABLE"),
            (429, "RESOURCE_EXHAUSTED"),
            (504, "UNAVAILABLE"),
        )
        for codigo_a, status_a in casos:
            for codigo_b, status_b in casos:
                with self.subTest(a=codigo_a, b=codigo_b):
                    ia._modelo_ruim_ate.clear()
                    sequencia = [
                        "modelo-a",
                        "modelo-b",
                        "gemini-3.5-flash-lite",
                    ]
                    chamados: list[str] = []

                    def _fake_chamar(
                        prompt: str,
                        modelo: str,
                        *,
                        timeout: float | None = None,
                        _a=codigo_a,
                        _sa=status_a,
                        _b=codigo_b,
                        _sb=status_b,
                    ) -> str:
                        chamados.append(modelo)
                        if modelo == "modelo-a":
                            raise _ErroApi(_a, _sa)
                        if modelo == "modelo-b":
                            raise _ErroApi(_b, _sb)
                        if modelo == "gemini-3.5-flash-lite":
                            return "ok lite"
                        raise AssertionError(f"modelo inesperado: {modelo}")

                    with (
                        patch.object(ia, "_sequencia_modelos", return_value=list(sequencia)),
                        patch.object(ia, "_chamar_modelo", side_effect=_fake_chamar),
                    ):
                        texto, modelo = ia._texto_com_reserva("prompt", "modelo-a")

                    self.assertEqual(texto, "ok lite")
                    self.assertEqual(modelo, "gemini-3.5-flash-lite")
                    self.assertEqual(chamados, sequencia)

    def test_sequencia_poe_modelo_ruim_no_fim(self) -> None:
        ia._marcar_modelo_ruim("gemini-3.5-flash", _ErroApi(429, "RESOURCE_EXHAUSTED"))
        ordem = ia._sequencia_modelos("gemini-3.5-flash")
        self.assertEqual(ordem[0], "gemini-3.5-flash-lite")
        self.assertEqual(ordem[-1], "gemini-3.5-flash")

    def test_erro_publico_amigavel(self) -> None:
        msg = ia._erro_publico(_ErroApi(429, "RESOURCE_EXHAUSTED"))
        self.assertIn("cota", msg.lower())
        self.assertNotIn("{", msg)

        msg503 = ia._erro_publico(_ErroApi(503, "UNAVAILABLE"))
        self.assertIn("sobrecarregado", msg503.lower())

        msg404 = ia._erro_publico(_ErroApi(404, "NOT_FOUND"))
        self.assertIn("encerrado", msg404.lower())


if __name__ == "__main__":
    unittest.main()

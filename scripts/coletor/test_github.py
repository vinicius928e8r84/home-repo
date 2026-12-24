import unittest
from datetime import date

from scripts.coletor import github


def item(numero):
    return {
        "repository_url": "https://api.github.com/repos/dona/projeto",
        "html_url": f"https://github.com/dona/projeto/issues/{numero}",
        "title": f"título {numero}",
        "created_at": "2026-01-02T10:00:00Z",
        "closed_at": "2026-01-03T10:00:00Z",
    }


def falso(total, incompleta=False):
    def chamar(*argumentos):
        if "user" in argumentos:
            return {"login": "dona"}
        if "repo" in argumentos:
            return [{"name": "projeto", "visibility": "PRIVATE"}]
        pagina = int(argumentos[-1].removeprefix("page="))
        numeros = range((pagina - 1) * github.POR_PAGINA, min(pagina * github.POR_PAGINA, total))
        return {"total_count": total, "incomplete_results": incompleta, "items": [item(numero) for numero in numeros]}

    return chamar


class Coletar(unittest.TestCase):
    def test_pagina_ate_o_fim_e_marca_o_privado(self):
        achados = list(github.coletar(date(2026, 1, 1), falso(150)))
        self.assertEqual(len(achados), 450)
        self.assertEqual(len({achado["id"] for achado in achados}), 450)
        self.assertFalse(any(achado["publico"] for achado in achados))

    def test_busca_incompleta_para_em_vez_de_perder(self):
        for chamar in (falso(github.TETO_DA_BUSCA + 1), falso(1, incompleta=True)):
            with self.assertRaises(RuntimeError):
                list(github.coletar(date(2026, 1, 1), chamar))

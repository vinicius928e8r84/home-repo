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


def com_segunda_pagina(numeros):
    inteiro = falso(150)

    def chamar(*argumentos):
        resposta = inteiro(*argumentos)
        if "page=2" in argumentos:
            resposta["items"] = [item(numero) for numero in numeros]
        return resposta

    return chamar


class Coletar(unittest.TestCase):
    def test_pagina_ate_o_fim_e_marca_o_privado(self):
        achados = list(github.coletar(date(2026, 1, 1), falso(150)))
        self.assertEqual(len(achados), 450)
        self.assertEqual(len({achado["id"] for achado in achados}), 450)
        self.assertFalse(any(achado["publico"] for achado in achados))

    def test_pagina_vazia_ou_repetida_para_em_vez_de_perder(self):
        for numeros in (range(0), range(60, 110)):
            with self.subTest(numeros=numeros), self.assertRaisesRegex(RuntimeError, "incompleta"):
                list(github.coletar(date(2026, 1, 1), com_segunda_pagina(numeros)))

    def test_pede_ordem_fixa(self):
        pedidos = []

        def chamar(*argumentos):
            pedidos.append(argumentos)
            return falso(1)(*argumentos)

        list(github.coletar(date(2026, 1, 1), chamar))
        buscas = [pedido for pedido in pedidos if "search/issues" in pedido]
        self.assertTrue(buscas and all("sort=created" in busca and "order=asc" in busca for busca in buscas))

    def test_busca_incompleta_para_em_vez_de_perder(self):
        for chamar in (falso(github.TETO_DA_BUSCA + 1), falso(1, incompleta=True)):
            with self.assertRaises(RuntimeError):
                list(github.coletar(date(2026, 1, 1), chamar))

import re
import unittest
from datetime import UTC, date, datetime, timedelta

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


def datado(numero, momento):
    data = f"{momento:%Y-%m-%dT%H:%M:%SZ}"
    return {**item(numero), "created_at": data, "closed_at": data}


def espalhados(total, inicio, passo):
    return [datado(numero, inicio + numero * passo) for numero in range(total)]


def _no_periodo(itens, consulta):
    periodo = consulta.split()[-1].split(":", 1)[1]
    inicio, _, fim = periodo.removeprefix(">=").partition("..")
    return [um for um in itens if inicio <= um["created_at"] and (not fim or um["created_at"] <= fim)]


def github_de_mentira(itens, incompleta=lambda total: False):
    base = falso(0)

    def chamar(*argumentos):
        if "search/issues" not in argumentos:
            return base(*argumentos)
        consulta = next(argumento for argumento in argumentos if argumento.startswith("q="))
        achados = _no_periodo(itens, consulta)
        fim = int(argumentos[-1].removeprefix("page=")) * github.POR_PAGINA
        if fim > 1000:
            raise AssertionError("o GitHub recusa página depois do resultado 1.000")
        pagina = achados[fim - github.POR_PAGINA : fim]
        return {"total_count": len(achados), "incomplete_results": incompleta(len(achados)), "items": pagina}

    return chamar


class Periodos(unittest.TestCase):
    def conferir_inteiro(self, achados, total):
        esperados = {item(numero)["html_url"] for numero in range(total)}
        for tipo, _, _ in github.BUSCAS:
            links = [achado["link"] for achado in achados if achado["tipo"] == tipo]
            self.assertEqual(len(links), total)
            self.assertEqual(set(links), esperados)

    def test_2500_itens_vem_todos_sem_repetir(self):
        itens = espalhados(2500, datetime(2026, 1, 1, tzinfo=UTC), timedelta(minutes=7))
        self.conferir_inteiro(list(github.coletar(date(2026, 1, 1), github_de_mentira(itens))), 2500)

    def test_1000_exatos_cabem_numa_busca_so(self):
        itens = espalhados(1000, datetime(2026, 1, 1, tzinfo=UTC), timedelta(minutes=7))
        pedidos = []

        def chamar(*argumentos):
            pedidos.append(argumentos)
            return github_de_mentira(itens)(*argumentos)

        self.conferir_inteiro(list(github.coletar(date(2026, 1, 1), chamar)), 1000)
        self.assertEqual(sum("search/issues" in pedido for pedido in pedidos), 30)

    def test_item_na_fronteira_vem_uma_vez_so(self):
        meio = datetime(2026, 1, 2, tzinfo=UTC)
        itens = espalhados(1201, meio - timedelta(minutes=600), timedelta(minutes=1))
        self.assertEqual(itens[600]["created_at"], "2026-01-02T00:00:00Z")
        agora = datetime(2026, 1, 3, tzinfo=UTC)
        self.conferir_inteiro(list(github.coletar(date(2026, 1, 1), github_de_mentira(itens), agora)), 1201)

    def test_desde_no_futuro_nao_inverte_o_periodo(self):
        consultas = []

        def chamar(*argumentos):
            consultas.extend(argumento for argumento in argumentos if argumento.startswith("q="))
            return github_de_mentira([])(*argumentos)

        self.assertEqual(list(github.coletar(date(2026, 1, 2), chamar, datetime(2026, 1, 1, tzinfo=UTC))), [])
        self.assertTrue(all(consulta.endswith(":2026-01-02T00:00:00Z..2026-01-02T00:00:00Z") for consulta in consultas))

    def test_periodo_que_nao_se_divide_mais_diz_qual_e(self):
        cheio = [datado(numero, datetime(2026, 1, 2, 10, 0, 30, tzinfo=UTC)) for numero in range(1001)]
        agora = datetime(2026, 1, 3, tzinfo=UTC)
        guardados = []
        with self.assertRaisesRegex(RuntimeError, r"mais de 1000 .* entre \S+Z e \S+Z") as parada:
            guardados.extend(github.coletar(date(2026, 1, 1), github_de_mentira(cheio), agora))
        inicio, fim = (datetime.fromisoformat(parte) for parte in re.findall(r"2026-\S+?Z", str(parada.exception)))
        self.assertTrue(inicio <= datetime(2026, 1, 2, 10, 0, 30, tzinfo=UTC) <= fim)
        self.assertLessEqual(fim - inicio, timedelta(minutes=1))
        self.assertEqual(guardados, [])

    def test_metade_incompleta_para_e_manda_rodar_de_novo(self):
        itens = espalhados(2500, datetime(2026, 1, 1, tzinfo=UTC), timedelta(minutes=7))
        chamar = github_de_mentira(itens, incompleta=lambda total: 0 < total <= 1000)
        guardados = []
        with self.assertRaisesRegex(RuntimeError, "incompleta: rode de novo"):
            guardados.extend(github.coletar(date(2026, 1, 1), chamar))
        self.assertEqual(guardados, [])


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

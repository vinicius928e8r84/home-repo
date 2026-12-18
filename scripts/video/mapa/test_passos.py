import copy
import unittest

from scripts.video.mapa import cena

PASSOS = {
    1: [("@fixo", 1)],
    2: [("@fixo", 1), ("just a system", 1), ("agents", 1), ("ticket", 1), ("ticket", 1), ("merged code", 1), ("merged code", 1), ("come back", 1), ("never sits", 1)],
    3: [("@inicio", 1), ("first thing", 1), ("not the way", 1), ("second thing", 1), ("No one removed", 1), ("fire your engineer", 1), ("Engineers still matter", 1), ("write the system", 1)],
    5: [("Trust Ladder", 1), ("human in it", 1), ("agent does alone", 1), ("little by little", 1), ("The more you trust", 1), ("more agents run", 1), ("one to five", 1), ("fifty", 1), ("a hundred", 1)],
    6: [("where does that leave", 1), ("two ends", 1), ("At the start", 1), ("at the end", 1), ("exploring", 1), ("implementing", 1), ("reviews", 1), ("runs without you", 1), ("leave the middle", 1), ("in time", 1), ("easy to undo", 1), ("your attention goes", 1)],
    7: [("@inicio", 1), ("more of the same", 1), ("good patterns", 1), ("good patterns", 1), ("more good code", 1), ("full of garbage", 1), ("agents copy", 1), ("hundred times", 1), ("lets a bad test", 1), ("bad code be merged", 1)],
    8: [("@inicio", 1), ("First the codebase", 1), ("then the checks", 1), ("then the factory", 1), ("codebase is good", 1)],
    9: [("@inicio", 1), ("just done the first", 1), ("fix the shape", 1), ("make it testable", 1), ("lock the shape", 1), ("feedback loops", 1), ("switch the factory on", 1)],
}


def lista(dados):
    return [(p["na"], p.get("vez", 1)) for p in dados["passos"]]


def carregar(n):
    return copy.deepcopy(cena.ler(cena.CENAS / f"parte-1-cena-{n}.json").dados)


class DeixasDeCadaCena(unittest.TestCase):
    def test_cada_cena_tem_as_deixas_e_as_vezes_da_lista_fixa_na_ordem(self):
        self.assertEqual(sorted(PASSOS), [int(c.rsplit("-", 1)[1]) for c in cena.chaves()])
        for n, esperado in PASSOS.items():
            with self.subTest(cena=n):
                self.assertEqual(lista(carregar(n)), esperado)

    def test_mutante_deixa_que_ninguem_diz(self):
        dados = carregar(5)
        dados["passos"][6]["na"] = "one to six"
        self.assertNotEqual(lista(dados), PASSOS[5])

    def test_mutante_deixas_trocadas(self):
        dados = carregar(5)
        dados["passos"][7]["na"], dados["passos"][8]["na"] = dados["passos"][8]["na"], dados["passos"][7]["na"]
        self.assertNotEqual(lista(dados), PASSOS[5])

    def test_mutante_passo_a_menos(self):
        dados = carregar(5)
        del dados["passos"][7]
        self.assertNotEqual(lista(dados), PASSOS[5])


if __name__ == "__main__":
    unittest.main()

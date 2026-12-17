import copy
import json
import unittest

from scripts.video.mapa import desenho, formas, travas_fala

CENA_4 = desenho.AQUI / "exemplos" / "parte-1-cena-4.json"


def cena_4():
    return json.loads(CENA_4.read_text(encoding="utf-8"))


def peca(documento, texto):
    return next(f for f in formas.pecas(documento) if formas.texto(f) == texto)


class MutantesDaFala(unittest.TestCase):
    def setUp(self):
        self.cena = cena_4()
        self.certo, _ = desenho.desenhar(self.cena)

    def achados(self, muda=None, falas=None):
        documento = copy.deepcopy(self.certo)
        if muda:
            muda(documento)
        return travas_fala.peca_tem_fala(documento, self.cena["falas"] if falas is None else falas)

    def um(self, achados, *trechos):
        self.assertEqual(len(achados), 1, achados)
        for trecho in trechos:
            self.assertIn(trecho, achados[0])

    def sem(self, trecho):
        return [fala for fala in self.cena["falas"] if trecho not in fala]

    def test_mutante_peca_sem_fala_e_passo_fora_da_ordem_das_falas(self):
        self.assertEqual(self.achados(), [])
        self.assertEqual(len(self.cena["falas"]), 8)
        self.um(self.achados(falas=self.sem("cron job")), "'cron job' (passo 8): nenhuma fala cita a peça")
        self.um(self.achados(lambda d: peca(d, "CD")["props"].update(richText=desenho.rico("merge queue"))), "'merge queue' (passo 16): nenhuma fala cita")
        self.assertEqual(len(self.achados(falas=[])), 17)
        self.assertEqual(len(self.achados(falas=self.sem("automated checks"))), 6)
        sem_agents = self.achados(falas=self.sem("who does the work"))
        self.assertEqual(len(sem_agents), 2, sem_agents)
        self.assertIn("'Agents' (passo 1): a fala que cita a peça está fora da ordem dos passos", sem_agents[0])
        self.assertIn("'Who does the work.' (passo 2): nenhuma fala cita", sem_agents[1])
        self.assertEqual(self.achados(falas=[fala.replace("The agent part", "The agents") for fala in self.cena["falas"]]), [])
        self.um(self.achados(falas=[fala.replace("lint rules", "lint and other rules") for fala in self.cena["falas"]]), "'lint rules' (passo 14)")
        self.assertEqual(self.achados(falas=[fala.upper().replace(",", " -") for fala in self.cena["falas"]]), [])
        frase = "Anything that can start work without you asking for it: an issue, a label, a clock. Every trigger is an accelerator."
        self.assertEqual(self.achados(falas=[fala.replace("An issue, a label, a clock.", "Issue. Label. Clock.") for fala in self.cena["falas"]]), [])
        self.um(self.achados(falas=[fala.replace("Triggers is anything that can start a work with, without you asking for it.", "Triggers start work.")
                                    .replace("An issue, a label, a clock.", "Issue. Label. Clock.") for fala in self.cena["falas"]]), f"'{frase}' (passo 4): nenhuma fala cita")

        def troca(a, b):
            def muda(documento):
                um, outro = peca(documento, a)["meta"], peca(documento, b)["meta"]
                um["passo"], outro["passo"] = outro["passo"], um["passo"]
            return muda

        self.um(self.achados(troca("CI", "CD")), "'CI' (passo 16): a fala que cita a peça está fora da ordem dos passos")
        self.um(self.achados(troca("issue", "label")), "'issue' (passo 6): a fala que cita a peça está fora da ordem")
        longe = self.achados(troca("Triggers", "Brakes"))
        self.assertEqual(len(longe), 2, longe)
        self.assertIn("'Brakes' (passo 3)", longe[0])
        self.assertIn("'Triggers' (passo 10)", longe[1])

        def marcador(documento):
            solto = copy.deepcopy(peca(documento, "CD"))
            solto.update(id="shape:marcador", type="geo", props={"geo": "rectangle", "w": 60, "h": 60, "color": "green"})
            documento["records"].append(solto)

        self.assertEqual(self.achados(marcador), [])
        self.assertEqual(travas_fala.palavras("It's the Brakes, has CDs"), ["its", "the", "brake", "has", "cds"])
        self.assertEqual(travas_fala.trechos("one two three four"), [["one", "two", "three"], ["two", "three", "four"]])
        self.assertEqual(self.achados(lambda d: peca(d, "Who does the work.")["props"].update(richText=desenho.rico("Who does the heavy work."))), [])
        so_agents = [f for f in formas.pecas(self.certo) if formas.texto(f) == "Agents"]
        self.assertEqual(travas_fala.do_quadro(["agent"], so_agents), [])
        self.assertEqual(len(travas_fala.do_quadro(["the", "agent"], so_agents)), 0)
        self.assertEqual(len(travas_fala.do_quadro(["the"], so_agents)), 1)


if __name__ == "__main__":
    unittest.main()

import copy
import json
import unittest

from scripts.video.mapa import desenho, formas, travas_fala

CENA_4 = desenho.AQUI / "exemplos" / "padaria.json"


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
        self.um(self.achados(falas=self.sem("daily box")), "'daily box' (passo 8): nenhuma fala cita a peça")
        self.um(self.achados(lambda d: peca(d, "FR")["props"].update(richText=desenho.rico("merge queue"))), "'merge queue' (passo 16): nenhuma fala cita")
        self.assertEqual(len(self.achados(falas=[])), 17)
        self.assertEqual(len(self.achados(falas=self.sem("careful taste"))), 6)
        sem_agents = self.achados(falas=self.sem("who bakes the day"))
        self.assertEqual(len(sem_agents), 2, sem_agents)
        self.assertIn("'Bakers' (passo 1): a fala que cita a peça está fora da ordem dos passos", sem_agents[0])
        self.assertIn("'Who bakes the day.' (passo 2): nenhuma fala cita", sem_agents[1])
        self.assertEqual(self.achados(falas=[fala.replace("The baker part", "The bakers") for fala in self.cena["falas"]]), [])
        self.um(self.achados(falas=[fala.replace("salt rules", "salt and other rules") for fala in self.cena["falas"]]), "'salt rules' (passo 14)")
        self.assertEqual(self.achados(falas=[fala.upper().replace(",", " -") for fala in self.cena["falas"]]), [])
        frase = "Whatever may begin a bake before one wakes up to call: an order, a phone, a timer. Every request is more flour used."
        self.assertEqual(self.achados(falas=[fala.replace("An order, a phone, a timer.", "Order. Phone. Timer.") for fala in self.cena["falas"]]), [])
        self.um(self.achados(falas=[fala.replace("Requests is whatever may begin a bake with, before one wakes up to call.", "Requests begin bakes.")
                                    .replace("An order, a phone, a timer.", "Order. Phone. Timer.") for fala in self.cena["falas"]]), f"'{frase}' (passo 4): nenhuma fala cita")

        def troca(a, b):
            def muda(documento):
                um, outro = peca(documento, a)["meta"], peca(documento, b)["meta"]
                um["passo"], outro["passo"] = outro["passo"], um["passo"]
            return muda

        self.um(self.achados(troca("OV", "FR")), "'OV' (passo 16): a fala que cita a peça está fora da ordem dos passos")
        self.um(self.achados(troca("order", "phone")), "'order' (passo 6): a fala que cita a peça está fora da ordem")
        longe = self.achados(troca("Requests", "Guards"))
        self.assertEqual(len(longe), 2, longe)
        self.assertIn("'Guards' (passo 3)", longe[0])
        self.assertIn("'Requests' (passo 10)", longe[1])

        def marcador(documento):
            solto = copy.deepcopy(peca(documento, "FR"))
            solto.update(id="shape:marcador", type="geo", props={"geo": "rectangle", "w": 60, "h": 60, "color": "green"})
            documento["records"].append(solto)

        self.assertEqual(self.achados(marcador), [])
        self.assertEqual(travas_fala.palavras("It's the Brakes, has CDs"), ["its", "the", "brake", "has", "cds"])
        self.assertEqual(travas_fala.trechos("one two three four"), [["one", "two", "three"], ["two", "three", "four"]])
        self.assertEqual(self.achados(lambda d: peca(d, "Who bakes the day.")["props"].update(richText=desenho.rico("Who bakes the whole day."))), [])
        so_agents = [f for f in formas.pecas(self.certo) if formas.texto(f) == "Bakers"]
        self.assertEqual(travas_fala.do_quadro(["baker"], so_agents), [])
        self.assertEqual(len(travas_fala.do_quadro(["the", "baker"], so_agents)), 0)
        self.assertEqual(len(travas_fala.do_quadro(["the"], so_agents)), 1)


if __name__ == "__main__":
    unittest.main()

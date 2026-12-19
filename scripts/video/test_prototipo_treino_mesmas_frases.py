import importlib.util
import unittest

if not importlib.util.find_spec("PIL"):
    raise unittest.SkipTest("sem PIL, o treino não é montado")

from scripts.video.prototipo_kit import montar as kit
from scripts.video.prototipo_treino import preparar
from scripts.video.prototipo_treino3 import montar


class MesmasFrases(unittest.TestCase):
    def test_a_pagina_antiga_treina_as_mesmas_frases_da_v3(self):
        base = kit.ler_kit(kit.AQUI / "bloco_d.json")
        antigas = {}
        for cena in preparar.origem_do_kit(base):
            for ponto in cena["unidades"]:
                for frase in ponto["frases"]:
                    antigas[frase["id"]] = frase["texto"]
        self.assertEqual(antigas, montar.textos(base))
        self.assertGreater(len(antigas), 40)

    def test_mutante_frase_diferente_entre_as_duas_paginas_reprova(self):
        base = kit.ler_kit(kit.AQUI / "bloco_d.json")
        base["cenas"][0]["pontos"][0]["frases"][0]["linhas"] = ["Another line entirely."]
        antigas = [f["texto"] for c in preparar.origem_do_kit(base) for p in c["unidades"] for f in p["frases"]]
        self.assertNotEqual(sorted(antigas), sorted(montar.textos(kit.ler_kit(kit.AQUI / "bloco_d.json")).values()))


if __name__ == "__main__":
    unittest.main()

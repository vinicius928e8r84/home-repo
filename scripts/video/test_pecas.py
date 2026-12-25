import json
import os
import tempfile
import unittest

from scripts.video import candidatas, candidatas_divisao, candidatas_limiares, pecas

DADOS = os.path.expanduser("~/video-dados")
FRASES = [
    {"cena": 1, "id": "a", "frase": "The prompt is not the factory, the repo is."},
    {"cena": 1, "id": "b", "frase": "Brakes keep the garbage out of the repository."},
]


def fala(texto, inicio, passo=0.3):
    return [{"inicio": inicio + i * passo, "fim": inicio + i * passo + 0.25, "palavra": w, "certeza": 0.9} for i, w in enumerate(texto.split())]


def ids(resultado):
    return {f["id"]: f["pecas"] for f in resultado}


class Pecas(unittest.TestCase):
    def test_frase_parcial_com_outras_palavras_vira_peca(self):
        achadas = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("so the garbage gets kept out of it", 5)}))
        self.assertEqual(len(achadas["b"]), 1)
        self.assertEqual(achadas["b"][0]["sessao"], "s1")
        self.assertEqual(achadas["b"][0]["texto_ouvido"], "so the garbage gets kept out of it")
        self.assertEqual(achadas["b"][0]["defeitos"], [])
        self.assertEqual(achadas[pecas.SOLTA], [])

    def test_peca_com_pouca_cobertura_nao_e_jogada_fora(self):
        achadas = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("just the repo", 5)}))
        self.assertEqual([p["texto_ouvido"] for p in achadas["a"]], ["just the repo"])

    def test_defeitos_entram_na_peca(self):
        achadas = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("brakes keep keep the garbage out of the repository", 5)}))
        self.assertEqual([d["tipo"] for d in achadas["b"][0]["defeitos"]], ["palavra repetida"])

    def test_palavras_extras_contam_a_parte_e_nao_sao_defeito(self):
        peca = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("brakes keep the garbage you know out of the repository", 5)}))["b"][0]
        self.assertEqual((peca["tropecos"], peca["palavras_extras"], peca["defeitos"]), (0, 2, []))

    def test_pausa_longa_nao_e_tropeco(self):
        peca = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("brakes keep the", 5) + fala("garbage out of the repository", 15)}))["b"][0]
        self.assertEqual([d["tipo"] for d in peca["defeitos"]], ["pausa longa"])
        self.assertEqual(peca["tropecos"], 0)

    def test_repeticao_conta_como_tropeco_e_nao_como_extra(self):
        peca = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("brakes keep keep the garbage out of the repository", 5)}))["b"][0]
        self.assertEqual((peca["tropecos"], peca["palavras_extras"]), (1, 0))

    def test_fala_fora_do_roteiro_vira_peca_solta_e_nada_se_perde(self):
        achadas = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("banana apple orange grape melon lemon", 5)}))
        self.assertEqual([p["texto_ouvido"] for p in achadas[pecas.SOLTA]], ["banana apple orange grape melon lemon"])
        self.assertEqual(achadas["a"] + achadas["b"], [])

    def test_fala_curta_fora_do_roteiro_nao_vira_peca(self):
        achadas = ids(pecas.pecas_da_cena(FRASES, {"s1": fala("banana apple", 5)}))
        self.assertEqual(achadas[pecas.SOLTA], [])

    def test_pausa_longa_dentro_da_peca_e_defeito(self):
        palavras = fala("the prompt is not", 0) + fala("the factory the repo is", 9)
        achadas = pecas.pausas_longas(palavras)
        self.assertEqual([(a["tipo"], a["s"], a["e"]) for a in achadas], [("pausa longa", 0.9 + 0.25, 9)])
        self.assertEqual(pecas.pausas_longas(fala("the prompt is not", 0)), [])

    def test_repeticao_e_defeito_e_palavra_trocada_nao(self):
        repetida = pecas.reinicios(fala("brakes keep keep the garbage out of the repository", 0), FRASES[1]["frase"])
        self.assertEqual([a["tipo"] for a in repetida], ["palavra repetida"])
        trocada = pecas.reinicios(fala("brakes hold the trash out of the repository", 0), FRASES[1]["frase"])
        self.assertEqual(trocada, [])

    def test_limiares_voltam_ao_normal(self):
        normal = candidatas_limiares.ACEITACAO, candidatas_limiares.COBERTURA_MINIMA, candidatas_limiares.COBERTURA_MINIMA
        with pecas.limiares_baixos():
            self.assertEqual(candidatas_divisao.ACEITACAO, pecas.ACEITACAO)
            self.assertEqual(candidatas_divisao.COBERTURA_MINIMA, pecas.COBERTURA_MINIMA)
            self.assertEqual(candidatas.COBERTURA_MINIMA, pecas.COBERTURA_MINIMA)
        self.assertEqual((candidatas_divisao.ACEITACAO, candidatas_divisao.COBERTURA_MINIMA, candidatas.COBERTURA_MINIMA), normal)

    def test_frases_vem_do_kit_sem_marcas(self):
        with tempfile.TemporaryDirectory() as pasta:
            kit = {"pontos": [{"frases": [{"id": "x-f1", "linhas": ["Ok^ay, / so_it *bak(ed)", "~me_~a *c^ake. ↘ //"]}]}]}
            with open(os.path.join(pasta, "cena_7.json"), "w", encoding="utf-8") as arquivo:
                json.dump(kit, arquivo)
            self.assertEqual(pecas.frases_do_kit(7, pasta), [{"cena": 7, "id": "x-f1", "frase": "Okay, so it baked me a cake."}])


ESCOLHIDOS = {
    9: ("2026-12-17_14-10", [(421, 495), (513, 596), (601, 710)]),
    10: ("2026-12-18_19-06", [(227, 325), (13.2, 172), (226, 327), (14, 173)]),
    11: ("2026-12-18_20-29", [(1178.5, 1365), (1406.6, 1535.1), (1179, 1361), (440, 833)]),
    12: ("2026-12-18_22-50", [(420.5, 500.3), (420, 498), (72, 164)]),
}


@unittest.skipUnless(os.path.isdir(f"{DADOS}/tomadas-p2-trabalho"), "transcrições reais ausentes")
class DadoReal(unittest.TestCase):
    def test_todo_take_escolhido_aparece_como_peca_de_frases_do_roteiro(self):
        for cena, (sessao, janelas) in ESCOLHIDOS.items():
            resultado = pecas.gerar(cena, [sessao], f"{DADOS}/tomadas-p2-trabalho")
            for inicio, fim in janelas:
                dentro = {f["id"] for f in resultado["frases"] if f["id"] != pecas.SOLTA for p in f["pecas"] if p["inicio_s"] < fim and p["fim_s"] > inicio}
                self.assertGreaterEqual(len(dentro), 4, (cena, inicio, fim))


if __name__ == "__main__":
    unittest.main()

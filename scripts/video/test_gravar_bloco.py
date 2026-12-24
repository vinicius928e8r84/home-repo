import json
import os
import tempfile
import unittest
from unittest import mock

from scripts.video.gravar.base import ErroDaGravacao
from scripts.video.montar.exige_numpy import exige_numpy

ROTEIRO = {"cenas": {"1": {"nome": "a", "tela": "Camera.", "falas": [{"titulo": "t", "texto": "The cache stores the latest build."}, {"titulo": "t", "texto": "Deploy it to the staging cluster."}]}}}


def palavras(frase, inicio=0.0):
    return [{"palavra": p, "inicio": inicio + i * 0.4, "fim": inicio + i * 0.4 + 0.3, "certeza": 0.9} for i, p in enumerate(frase.split())]


@exige_numpy
class Bloco(unittest.TestCase):
    def setUp(self):
        from scripts.video.gravar import bloco
        self.bloco = bloco
        self.pasta = tempfile.mkdtemp()
        self.roteiro = os.path.join(self.pasta, "roteiro.json")
        with open(self.roteiro, "w", encoding="utf-8") as arquivo:
            json.dump(ROTEIRO, arquivo)

    def frases(self):
        return self.bloco.frases_do_bloco(self.roteiro, [1], os.path.join(self.pasta, "sem-kit"))

    def test_so_a_frase_dita_inteira_fica_pronta_e_a_outra_vai_para_o_regravar(self):
        frases = self.frases()
        dito = palavras("The cache stores the latest build.") + palavras("Deploy it to the", 10.0)
        prontas = self.bloco.prontas_por_frase(frases, {"a.mp4": dito})
        self.assertEqual([f["frase"] for f in frases if f["id"] in prontas], ["The cache stores the latest build."])
        texto = self.bloco.texto_do_regravar(frases, prontas, [1])
        self.assertIn("Deploy it to the staging cluster.", texto)
        self.assertNotIn("The cache stores", texto)
        self.assertFalse(self.bloco.cobertura_do_bloco(frases, prontas).estado == "ok")

    def test_com_todas_as_frases_nao_ha_regravar(self):
        frases = self.frases()
        dito = palavras("The cache stores the latest build.") + palavras("Deploy it to the staging cluster.", 10.0)
        prontas = self.bloco.prontas_por_frase(frases, {"a.mp4": dito})
        self.assertIn("Nenhuma frase faltando", self.bloco.texto_do_regravar(frases, prontas, [1]))

    def test_cena_que_o_roteiro_nao_tem_recusa(self):
        with self.assertRaises(ErroDaGravacao):
            self.bloco.frases_do_bloco(self.roteiro, [7], self.pasta)

    def test_transcricao_vai_para_o_cache_com_nome_sem_espaco_e_nao_roda_duas_vezes(self):
        video = os.path.join(self.pasta, "sf-v3 2026-12-25 10-00-00.mp4")
        open(video, "wb").close()
        with mock.patch.object(self.bloco, "transcrever", return_value=palavras("hello world")) as t:
            self.bloco.palavras_do_arquivo(video, self.pasta, 1, lambda: None)
            lidas = self.bloco.palavras_do_arquivo(video, self.pasta, 1, lambda: None)
        self.assertEqual(t.call_count, 1)
        self.assertEqual([p["palavra"] for p in lidas], ["hello", "world"])
        self.assertTrue(os.path.isfile(os.path.join(self.pasta, self.bloco.CACHE, "sf-v3_2026-12-25_10-00-00.json")))


if __name__ == "__main__":
    unittest.main()
